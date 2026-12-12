"""Headless, parser-only Databricks static analysis."""

from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
from importlib.metadata import version
from urllib.parse import quote

from sqlglot import exp, parse_one, tokenize
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers
from sqlglot.optimizer.scope import Scope as ParserScope, traverse_scope

from . import static_rules as rules
from .report import (
    ColumnReference, Coverage, Dependency, Engine, Evidence, Finding, Fragment,
    Gap, Provenance, Report, Scope, SourceRelation, Statement, Status,
)
from .static_sql import DIALECT, Region, relation_templates, rendered, statement_regions

CAPABILITIES = (
    "statement_boundaries", "parse", "scope_graph", "source_relations",
    "column_references", "input_resolution", rules.STAR, rules.NULL_REJECTION, rules.FANOUT,
)
LIMITATIONS = (
    "Catalog objects, columns on base relations and actual row impact are unverified.",
    "Rule coverage applies to the listed detectors and their supported expression shapes.",
    "Star expansion, data-backed diagnostics and Databricks execution require separate evidence.",
)


def normalize_sql(sql: str) -> str:
    return sql.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def coverage(default: Coverage, **overrides: Coverage) -> dict[str, Coverage]:
    return dict.fromkeys(CAPABILITIES, default) | {
        "translation": Coverage.NOT_APPLICABLE,
        "execution": Coverage.NOT_APPLICABLE,
        "instrumentation": Coverage.NOT_APPLICABLE,
        "cross_engine_comparison": Coverage.NOT_APPLICABLE,
    } | overrides


def make_report(status: Status, sql: str | None, **sections) -> Report:
    return Report(
        status=status,
        coverage=sections.pop("coverage", coverage(Coverage.NOT_ASSESSED)),
        dialect=DIALECT,
        parser=Engine("sqlglot", version("sqlglot")),
        provenance=Provenance(
            version("tracesql"), "databricks-static-1",
            sha256(sql.encode("utf-8")).hexdigest() if sql is not None else None,
            "UTF-8 with optional initial BOM, LF newlines",
        ),
        limitations=LIMITATIONS,
        **sections,
    )


def analyze(sql: str) -> Report:
    """Analyze SQL text. Adapter I/O and unexpected faults are handled by the caller."""
    sql = normalize_sql(sql)
    try:
        tokens = tokenize(sql, read=DIALECT)
    except TokenError:
        return make_report(
            Status.UNSUPPORTED, sql,
            coverage=coverage(Coverage.NOT_ASSESSED, statement_boundaries=Coverage.UNSUPPORTED),
            gaps=(Gap("token_error", detail="The tokenizer could not establish script boundaries."),),
        )
    statements, findings, relations = [], [], set()
    session_unknown = False
    for number, region in enumerate(statement_regions(sql, tokens), 1):
        result = analyze_region(sql, region, f"s{number}", session_unknown)
        statements.append(result.statement)
        findings.extend(result.findings)
        relations.update(result.relations)
        session_unknown |= result.may_change_session
    if not statements:
        return make_report(Status.REJECTED, sql, gaps=(Gap("empty_input", detail="Provide a SQL statement."),))

    statuses = {statement.status for statement in statements}
    if statuses == {Status.COMPLETED}:
        status = Status.COMPLETED
    elif statuses == {Status.UNSUPPORTED}:
        status = Status.UNSUPPORTED
    else:
        status = Status.INCOMPLETE
    combined = {}
    for capability in statements[0].coverage:
        values = {statement.coverage[capability] for statement in statements}
        combined[capability] = values.pop() if len(values) == 1 else Coverage.PARTIAL
    return make_report(
        status, sql, coverage=combined, statements=tuple(statements), findings=tuple(findings),
        source_relations=tuple(sorted(relations, key=lambda relation: relation.id)),
    )


@dataclass(frozen=True)
class RegionResult:
    statement: Statement
    findings: tuple[Finding, ...] = ()
    relations: frozenset[SourceRelation] = frozenset()
    may_change_session: bool = False


def analyze_region(sql: str, region: Region, statement_id: str, session_unknown: bool) -> RegionResult:
    original = Fragment(region.sql, "source_statement")

    def unsupported(gap: Gap, changes_session: bool = False, **assessed: Coverage) -> RegionResult:
        assessed.setdefault("statement_boundaries", Coverage.COMPLETE)
        return RegionResult(
            Statement(statement_id, Status.UNSUPPORTED, coverage(Coverage.NOT_ASSESSED, **assessed),
                      original, (gap,)),
            may_change_session=changes_session,
        )

    if not region.boundary_known:
        return unsupported(
            Gap("unmodeled_statement_boundary", original),
            statement_boundaries=Coverage.UNSUPPORTED,
        )
    templates, gap = relation_templates(sql, region.tokens)
    if gap:
        return unsupported(gap, changes_session=not starts_query(region))
    try:
        tree = parse_one(region.sql, read=DIALECT)
    except ParseError as error:
        return unsupported(
            Gap("parse_error", detail=error.errors[0]["description"]),
            changes_session=not starts_query(region), parse=Coverage.UNSUPPORTED,
        )
    with_clause = tree.args.get("with_")
    if not isinstance(tree, (exp.Select, exp.SetOperation)) or tree.find(exp.Into, exp.Command):
        return unsupported(Gap("unsupported_statement", original), changes_session=True,
                           parse=Coverage.COMPLETE)
    if with_clause and with_clause.recursive:
        return unsupported(Gap("unsupported_statement", original),
                           parse=Coverage.COMPLETE)
    try:
        return analyze_query(
            normalize_identifiers(tree, dialect=DIALECT), templates, statement_id, original, session_unknown,
        )
    except OptimizeError as error:
        return unsupported(Gap("unsupported_scope", detail=str(error)),
                           parse=Coverage.COMPLETE, scope_graph=Coverage.UNSUPPORTED)


def starts_query(region: Region) -> bool:
    return region.tokens[0].text.upper() in {"SELECT", "WITH"}


def scope_ids(scopes: list[ParserScope], statement_id: str) -> dict[ParserScope, str]:
    ids = {}
    ordinals = {}
    counts = Counter()
    for scope in scopes:
        key = (scope.parent, scope.scope_type)
        counts[key] += 1
        ordinals[scope] = counts[key]
    for scope in reversed(scopes):
        if scope.parent is None:
            ids[scope] = f"{statement_id}/root"
            continue
        kind = scope.scope_type.name.lower()
        wrapper = scope.expression.parent
        alias = wrapper.alias if wrapper is not None and kind in {"cte", "derived_table"} else ""
        # Escape path delimiters in quoted SQL aliases.
        label = quote(alias, safe="") if alias else f"#{ordinals[scope]}"
        if kind in {"subquery", "set_operation", "udtf"}:
            label = str(ordinals[scope])
        ids[scope] = f"{ids[scope.parent]}/{kind}[{label}]"
    if len(set(ids.values())) != len(ids):
        raise OptimizeError("Ambiguous named scopes")
    return ids


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    columns: frozenset[str] | None = None


def source_details(source, ids, templates) -> tuple[Source | None, SourceRelation | None, Gap | None]:
    if isinstance(source, ParserScope) and source in ids and not source.is_udtf:
        outputs = source.outer_columns or [
            item.output_name if isinstance(item, (exp.Column, exp.Alias)) else ""
            for item in source.expression.selects
        ]
        columns = (
            frozenset(outputs) if all(outputs) and "*" not in outputs and len(set(outputs)) == len(outputs)
            else None
        )
        return Source(ids[source], "reads_scope", columns), None, None
    if isinstance(source, exp.Table) and isinstance(source.this, exp.Identifier):
        name = ".".join(rendered(part).sql for part in source.parts)
        relation = SourceRelation(f"relation:{name}", name)
        return Source(relation.id, "reads_relation"), relation, None
    expression = source.expression if isinstance(source, ParserScope) else source
    expression = expression.this if isinstance(expression, exp.Table) else expression
    if isinstance(expression, exp.Placeholder) and expression.args.get("widget"):
        inner = expression.this
        if isinstance(inner, exp.Placeholder) and inner.name in templates:
            return None, None, Gap("relation_template", Fragment(templates[inner.name], "source_excerpt"))
    if isinstance(expression, exp.Anonymous) and expression.name.upper() == "IDENTIFIER":
        return None, None, Gap("identifier_parameter", rendered(expression))
    return None, None, Gap("unsupported_relation", rendered(expression))


def resolve_column(column, scope, sources, ids):
    fragment = rendered(column)
    local = sources[scope]
    if column.db or column.catalog:
        return None, Gap("multipart_column", fragment)
    if column.table:
        owner = scope
        while column.table not in sources[owner] and owner.can_be_correlated and owner.parent is not None:
            owner = owner.parent
        if column.table not in sources[owner]:
            return None, Gap("unknown_qualifier", fragment)
        target = sources[owner][column.table]
        if target is None:
            return None, Gap("unresolved_source_column", fragment)
        if target.columns is not None and not column.is_star and column.name not in target.columns:
            return None, Gap("unknown_projected_column", fragment)
        resolution = "qualified_source" if owner is scope else "correlated_source"
        return ColumnReference(fragment, ids[owner], target.id, resolution), None

    if any(join.args.get("using") or join.method == "NATURAL"
           for join in scope.expression.args.get("joins") or ()):
        return None, Gap("merged_join_column", fragment)
    if any(source is None or source.columns is None for source in local.values()):
        return None, Gap("unknown_schema", fragment)
    candidates = [source for source in local.values() if column.name in source.columns]
    if len(candidates) != 1:
        code = "ambiguous_column" if candidates else "unknown_column"
        return None, Gap(code, fragment)
    return ColumnReference(fragment, ids[scope], candidates[0].id, "projected_column"), None


def reachable_gaps(scope, dependencies, local_gaps):
    seen = {scope}
    affected = set()
    pending = list(dependencies[scope])
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        if local_gaps[current]:
            affected.add(current)
        pending.extend(dependencies[current])
    return affected


def analyze_query(tree, templates, statement_id, original, session_unknown):
    scopes = traverse_scope(tree)
    if not scopes:
        raise OptimizeError("The parser did not provide a supported query scope")
    ids = scope_ids(scopes, statement_id)
    sources = {scope: {} for scope in scopes}
    local_gaps = {scope: [] for scope in scopes}
    dependencies = {scope: set() for scope in scopes}
    edges, relations, scope_reports, findings = [], set(), [], []
    source_gap = False
    column_gap = False

    for scope in scopes:
        scope_id = ids[scope]
        for related, kind in (
            (scope.subquery_scopes, "uses_subquery"),
            (scope.set_operation_scopes, "uses_set_operand"),
        ):
            for child in related:
                dependencies[scope].add(child)
                edges.append(Dependency(scope_id, ids[child], kind))
        for join in scope.expression.args.get("joins") or ():
            if join.is_semi_or_anti_join:
                source_gap = True
                local_gaps[scope].append(Gap("unsupported_join", rendered(join, "JOIN")))
        for alias, (reference, selected) in scope.selected_sources.items():
            source, relation, gap = source_details(selected, ids, templates)
            pivots = reference.args.get("pivots") or ()
            if pivots:
                column_gap = True
                local_gaps[scope].extend(Gap("unsupported_pivot_binding", rendered(pivot)) for pivot in pivots)
            sources[scope][alias] = source
            if gap:
                source_gap = True
                target_id = ids[selected] if isinstance(selected, ParserScope) and selected in ids else (
                    f"{scope_id}/input[{len(sources[scope])}]"
                )
                local_gaps[scope].append(replace(gap, id=target_id))
                edges.append(Dependency(scope_id, target_id, "unresolved_input", alias))
                if isinstance(selected, ParserScope) and selected in ids:
                    dependencies[scope].add(selected)
                continue
            edges.append(Dependency(scope_id, source.id, source.kind, alias))
            if relation is not None:
                relations.add(relation)
            else:
                dependencies[scope].add(selected)

    columns = {}
    for scope in scopes:
        references = []
        for placeholder in scope.find_all(exp.Placeholder):
            if not placeholder.args.get("widget"):
                local_gaps[scope].append(Gap("unbound_value", rendered(placeholder)))
        for column in scope.find_all(exp.Column):
            reference, gap = resolve_column(column, scope, sources, ids)
            if gap:
                column_gap = True
                local_gaps[scope].append(gap)
            else:
                references.append(reference)
        columns[scope] = tuple(dict.fromkeys(references))

    risks_skipped = False
    for scope in scopes:
        affected = reachable_gaps(scope, dependencies, local_gaps)
        parent_id = ids[scope.parent] if scope.parent is not None else None
        scope_id = ids[scope]
        scope_reports.append(Scope(
            scope_id, parent_id, scope.scope_type.name.lower(), tuple(dict.fromkeys(local_gaps[scope])),
            tuple(sorted(ids[item] for item in affected)), columns[scope],
        ))
        matches = list(rules.select_stars(scope))
        if isinstance(scope.expression, exp.Select):
            blocked = session_unknown or any(
                gap.code != "unbound_value" for item in affected | {scope} for gap in local_gaps[item]
            )
            risks_skipped |= blocked
            if not blocked:
                matches.extend(rules.risks(scope, set(sources[scope])))
        counts = Counter()
        for match in matches:
            counts[match.rule] += 1
            advisory = match.evidence == Evidence.CONDITIONAL_RISK
            findings.append(Finding(
                f"{scope_id}/{match.rule}[{counts[match.rule]}]", match.rule, statement_id, scope_id,
                match.fragment, "medium" if advisory else "info",
                "conditional" if advisory else "high", match.evidence, match.assumptions,
                ("Static SQL establishes the expression shape. Catalog, data and intent remain unverified.",)
                if advisory else ("Expanded columns require catalog metadata.",),
                match.consequence, match.verification, match.related,
            ))

    gaps = (
        (Gap("unmodeled_session_context", detail="A preceding statement may change name resolution."),)
        if session_unknown else ()
    )
    status = Status.INCOMPLETE if gaps or any(local_gaps.values()) else Status.COMPLETED
    assessed = coverage(Coverage.COMPLETE)
    if source_gap or session_unknown:
        assessed["source_relations"] = Coverage.PARTIAL
    if column_gap or source_gap or session_unknown:
        assessed["column_references"] = Coverage.PARTIAL
    if source_gap or session_unknown or any(
        gap.code == "unbound_value" for gaps_in_scope in local_gaps.values() for gap in gaps_in_scope
    ):
        assessed["input_resolution"] = Coverage.PARTIAL
    if risks_skipped:
        assessed[rules.NULL_REJECTION] = assessed[rules.FANOUT] = Coverage.PARTIAL
    return RegionResult(
        Statement(statement_id, status, assessed, original, gaps, tuple(scope_reports), tuple(edges)),
        tuple(findings), frozenset(relations),
    )
