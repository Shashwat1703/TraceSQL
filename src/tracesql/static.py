"""Headless, parser-only Databricks static analysis."""

from collections import Counter
from dataclasses import dataclass, fields, replace
from json import JSONEncoder
from hashlib import sha256
from importlib.metadata import version
from urllib.parse import quote
import re

from sqlglot.dialects.databricks import Databricks
from sqlglot.errors import ErrorLevel

from sqlglot import exp, tokenize
from sqlglot.tokens import TokenType
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers
from sqlglot.optimizer.scope import Scope as ParserScope, traverse_scope

from . import static_rules as rules
from .report import (
    ColumnReference, Coverage, Dependency, Engine, Evidence, StaticFinding as Finding,
    Gap, Provenance, Report, StaticScope, SourceRelation, StaticStatement as Statement, Status,
)
from . import static_limits as limits
from .static_semantics import RULES, evaluate
from .static_sql import (CLOSERS, OPENERS, DIALECT, Navigator, Region, excerpt, rendered, restorations,
                         restored, statement_regions)
from .static_templates import SLOT, prepare
from .syntax import Malformed, StructuralChecks, location, parser_gap

CAPABILITIES = (
    "statement_boundaries", "parse", "scope_graph", "source_relations",
    "column_references", "input_resolution", *RULES,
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


class StaticParser(StructuralChecks, Databricks.Parser):
    strict_trailing_commas = True

    def _projection_item(self):
        item = super()._projection_item()
        if isinstance(item, (exp.Alias, exp.Aliases)):
            value = item.this.unnest()
            star = value.this if isinstance(value, exp.Column) else value
            if isinstance(star, exp.Star):
                pos = star.meta.get("start")
                if pos is not None and self.sql[pos:pos + 1] == "*":
                    alias = item.args.get("alias")
                    token = self._prev
                    verified = alias and (token.start, token.end) == (alias.meta.get("start"), alias.meta.get("end"))
                    self._invalid("wildcard_alias", token if verified else None)
        return item


def reject(code):
    return make_report(Status.REJECTED, None, gaps=(Gap(code),))


def analyze(sql: str, *, expected_grain: list[str] | tuple[str, ...] | None = None) -> Report:
    """Inspect bounded SQL. Grain names refer to output dimensions of a single statement."""
    if not isinstance(sql, str):
        return reject("invalid_input")
    try:
        limits.check(len(sql), limits.INPUT_BYTES, "input_byte_limit")
        limits.check(len(sql.encode("utf-8")), limits.INPUT_BYTES, "input_byte_limit")
        if expected_grain is not None and (
            not isinstance(expected_grain, (list, tuple)) or not 1 <= len(expected_grain) <= 32
            or any(not isinstance(name, str) or len(name) > 128 or
                   not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) for name in expected_grain)
            or len({name.lower() for name in expected_grain}) != len(expected_grain)
        ):
            return reject("invalid_expected_grain")
        report = analyze_script(normalize_sql(sql), {n.lower() for n in expected_grain or ()})
        # Match Report.to_json's pretty JSON, stopping before building an oversized string.
        encoder = JSONEncoder(indent=2, sort_keys=True,
                              default=lambda obj: {f.name: getattr(obj, f.name) for f in fields(obj)})
        size = 1  # terminating newline
        for piece in encoder.iterencode(report):
            size += len(piece)  # ensure_ascii=True
            limits.check(size, limits.REPORT_BYTES, "report_byte_limit")
        return report
    except UnicodeEncodeError:
        return reject("invalid_encoding")
    except limits.LimitExceeded as error:
        return reject(error.code)
    except RecursionError:
        return reject("nesting_limit")
    except Exception:
        # Adapter boundary for unexpected parser faults. Exclude exception text and caller input.
        return make_report(Status.FAILED, None, gaps=(Gap("analysis_failed"),))


def analyze_script(sql, declared):
    try:
        tokens = tokenize(sql, read=DIALECT)
    except TokenError:
        return make_report(
            Status.UNSUPPORTED, sql,
            coverage=coverage(Coverage.NOT_ASSESSED, statement_boundaries=Coverage.UNSUPPORTED),
            gaps=(parser_gap("token_error", "The tokenizer could not establish script boundaries."),),
        )
    limits.check(len(tokens), limits.TOKENS, "token_limit")
    depth = 0
    for token in tokens:
        if token.token_type in OPENERS or token.token_type.name == "CASE":
            depth += 1
            limits.check(depth, limits.NESTING, "nesting_limit")
        elif token.token_type in CLOSERS or token.token_type.name == "END":
            depth = max(0, depth - 1)
    regions = list(statement_regions(sql, tokens))
    limits.check(len(regions), limits.STATEMENTS, "statement_limit")
    if declared and len(regions) != 1:
        return reject("grain_requires_single_statement")
    statements, findings, relations = [], [], set()
    budget = Counter()
    session_unknown = False
    for number, region in enumerate(regions, 1):
        result = analyze_region(sql, region, f"s{number}", session_unknown, declared, budget)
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


def analyze_region(sql: str, region: Region, statement_id: str, session_unknown: bool,
                   declared, budget) -> RegionResult:
    start = region.tokens[0].start
    original = excerpt(sql, start, start + len(region.sql), "source_statement")
    templates = {}

    def statement_location():
        return location(sql, start, start + len(region.sql), "statement")

    def unsupported(gap: Gap, changes_session: bool = False, **assessed: Coverage) -> RegionResult:
        assessed.setdefault("statement_boundaries", Coverage.COMPLETE)
        return RegionResult(
            Statement(statement_id, Status.UNSUPPORTED, coverage(Coverage.NOT_ASSESSED, **assessed),
                      original, (gap,), templates=tuple(templates.values()), expected_grain=tuple(sorted(declared))),
            may_change_session=changes_session,
        )

    if not region.boundary_known:
        if (region.unmatched and starts_query(region)
                and region.unmatched.token_type not in (TokenType.L_BRACE, TokenType.R_BRACE)):
            token = region.unmatched
            problem = Malformed("unmatched_delimiter", token)
            return unsupported(problem.gap("unmodeled_statement_boundary", statement_id,
                                           location(sql, token.start, token.end + 1, "exact_token")),
                               statement_boundaries=Coverage.UNSUPPORTED)
        return unsupported(
            Gap("unmodeled_statement_boundary", original),
            statement_boundaries=Coverage.UNSUPPORTED,
        )
    prepared = prepare(sql, region)
    templates = prepared.slots
    if prepared.gap:
        return unsupported(prepared.gap, changes_session=not starts_query(region))
    try:
        parser = StaticParser(dialect=Databricks(), max_nodes=limits.AST_NODES,
                              error_level=ErrorLevel.IMMEDIATE)
        trees = parser.parse(tokenize(prepared.sql, read=DIALECT), prepared.sql)
        if len(trees) != 1 or trees[0] is None:
            return unsupported(parser_gap("parse_error", "Expected one parseable statement.",
                                          statement_id, statement_location()), parse=Coverage.UNSUPPORTED)
        tree = trees[0]
        stack = [(tree, 1)]
        while stack:
            node, depth = stack.pop()
            if isinstance(node, exp.Star):
                position = node.meta.get("start")
                node.meta["source_star"] = position is not None and prepared.sql[position:position + 1] == "*"
            budget["ast"] += 1
            limits.check(budget["ast"], limits.AST_NODES, "ast_node_limit")
            limits.check(depth, limits.AST_DEPTH, "ast_depth_limit")
            stack.extend((child, depth + 1) for child in node.iter_expressions())
    except Malformed as error:
        span = prepared.original_token(sql, region, error.token) if error.token is not None else None
        fragment = statement_location()
        if span:
            first, end = span
            fragment = location(sql, end if error.insertion else first, end,
                                "insertion_boundary" if error.insertion else "exact_token")
        return unsupported(error.gap("parse_error", statement_id, fragment),
                           changes_session=not starts_query(region), parse=Coverage.UNSUPPORTED)
    except ParseError as error:
        message = error.errors[0]["description"] if error.errors else ""
        if message.startswith("Maximum number of AST nodes"):
            raise limits.LimitExceeded("ast_node_limit") from None
        if message.startswith("Maximum recursion depth"):
            raise limits.LimitExceeded("nesting_limit") from None
        return unsupported(
            parser_gap("parse_error", "SQLGlot could not parse this statement in Databricks mode.",
                       statement_id, statement_location()),
            changes_session=not starts_query(region), parse=Coverage.UNSUPPORTED,
        )
    if not isinstance(tree, (exp.Select, exp.SetOperation)) or tree.find(exp.Into, exp.Command, exp.DML, exp.DDL):
        return unsupported(Gap("unsupported_statement", original), changes_session=True,
                           parse=Coverage.COMPLETE)
    if any(not isinstance(cte.this, exp.Query) for cte in tree.find_all(exp.CTE)):
        return unsupported(Gap("unsupported_scope", detail="The parser did not identify a query in a CTE body."),
                           parse=Coverage.COMPLETE, scope_graph=Coverage.UNSUPPORTED)
    for table in tree.find_all(exp.Table):
        if isinstance(table.this, exp.Placeholder) and table.this.name in templates:
            name = table.this.name
            templates[name] = replace(templates[name], kind="identifier", transformation="opaque_relation_parameter")
    table_parts = {part.name for table in tree.find_all(exp.Table) for part in table.parts
                   if isinstance(part, exp.Identifier)}
    for name, item in templates.items():
        if item.transformation == "opaque_relation" and name not in table_parts:
            return unsupported(Gap("unsupported_template", item.fragment))
    if any(SLOT.search(name) for name in table_parts):
        return unsupported(Gap("unsupported_template", original))
    if any(clause.recursive for clause in tree.find_all(exp.With)):
        return unsupported(Gap("unsupported_statement", original),
                           parse=Coverage.COMPLETE)
    restore_token = restorations.set(templates)
    try:
        return analyze_query(
            normalize_identifiers(tree, dialect=DIALECT), templates, statement_id, original, session_unknown,
            declared, budget, Navigator(sql, region, prepared.edits),
        )
    except OptimizeError:
        return unsupported(Gap("unsupported_scope", detail="Scope names or sources could not be resolved."),
                           parse=Coverage.COMPLETE, scope_graph=Coverage.UNSUPPORTED)
    finally:
        restorations.reset(restore_token)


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


def known_width(query):
    if isinstance(query, exp.Subquery):
        return known_width(query.this)
    if isinstance(query, exp.SetOperation):
        left = known_width(query.left)
        return left if left is not None and left == known_width(query.right) else None
    if isinstance(query, exp.Select) and not any(item.is_star for item in query.selects):
        return len(query.selects)
    return None


def source_details(source, ids, templates) -> tuple[Source | None, SourceRelation | None, Gap | None]:
    if isinstance(source, ParserScope) and source in ids and not source.is_udtf:
        outputs = source.outer_columns or [
            item.output_name if isinstance(item, (exp.Column, exp.Alias)) else ""
            for item in source.expression.selects
        ]
        columns = (
            frozenset(outputs) if outputs and len(outputs) == known_width(source.expression)
            and all(outputs) and "*" not in outputs and len(set(outputs)) == len(outputs)
            else None
        )
        return Source(ids[source], "reads_scope", columns), None, None
    if isinstance(source, exp.Table) and isinstance(source.this, exp.Identifier):
        for part in source.parts:
            if part.name in templates:
                return None, None, Gap("relation_template", templates[part.name].fragment)
        name = ".".join(part.sql(dialect=DIALECT, comments=False) for part in source.parts)
        relation = SourceRelation(f"relation:{name}", name)
        return Source(relation.id, "reads_relation"), relation, None
    expression = source.expression if isinstance(source, ParserScope) else source
    expression = expression.this if isinstance(expression, exp.Table) else expression
    if isinstance(expression, exp.Placeholder) and expression.name in templates:
        return None, None, Gap("relation_template", templates[expression.name].fragment)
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
        if target.kind == "reads_scope" and target.columns is None and not column.is_star:
            return None, Gap("uncertain_projection", fragment)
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


def analyze_query(tree, templates, statement_id, original, session_unknown, declared, budget, navigator):
    scopes = traverse_scope(tree)
    if not scopes:
        raise OptimizeError("The parser did not provide a supported query scope")
    budget["scopes"] += len(scopes)
    limits.check(budget["scopes"], limits.SCOPES, "scope_limit")
    ids = scope_ids(scopes, statement_id)
    sources = {scope: {} for scope in scopes}
    local_gaps = {scope: [] for scope in scopes}
    dependencies = {scope: set() for scope in scopes}
    edges, relations, scope_reports, findings = [], set(), [], []
    source_gap = False
    column_gap = False

    for scope in scopes:
        scope_id = ids[scope]
        budget["edges"] += len(scope.subquery_scopes) + len(scope.set_operation_scopes) + len(scope.selected_sources)
        limits.check(budget["edges"], limits.EDGES, "dependency_limit")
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
                edges.append(Dependency(scope_id, target_id, "unresolved_input", restored(alias)))
                if isinstance(selected, ParserScope) and selected in ids:
                    dependencies[scope].add(selected)
                continue
            edges.append(Dependency(scope_id, source.id, source.kind, alias))
            if relation is not None:
                relations.add(relation)
            else:
                dependencies[scope].add(selected)

    scopes_by_id = {scope_id: scope for scope, scope_id in ids.items()}
    columns = {}
    for scope in scopes:
        references = []
        for placeholder in scope.find_all(exp.Placeholder):
            if not placeholder.args.get("widget"):
                item = templates.get(placeholder.name)
                if not item or item.kind == "value":
                    local_gaps[scope].append(Gap("unbound_value", item.fragment if item else rendered(placeholder)))
        correlated = set()
        for column in scope.find_all(exp.Column):
            reference, gap = resolve_column(column, scope, sources, ids)
            if gap:
                column_gap = True
                local_gaps[scope].append(gap)
            else:
                references.append(reference)
                if reference.resolution == "correlated_source":
                    correlated.add((reference.target_id, column.table))
                    if reference.target_id in scopes_by_id:
                        dependencies[scope].add(scopes_by_id[reference.target_id])
        budget["edges"] += len(correlated)
        limits.check(budget["edges"], limits.EDGES, "dependency_limit")
        edges.extend(Dependency(ids[scope], target, "correlates_to", alias)
                     for target, alias in sorted(correlated))
        columns[scope] = tuple(dict.fromkeys(references))

    rule_states = {rule: [] for rule in RULES}
    for scope in scopes:
        affected = reachable_gaps(scope, dependencies, local_gaps)
        parent_id = ids[scope.parent] if scope.parent is not None else None
        scope_id = ids[scope]
        blocked = session_unknown or any(
            gap.code != "unbound_value" for item in affected | {scope} for gap in local_gaps[item]
        )
        matches, states, observations = evaluate(scope, set(sources[scope]), blocked, declared,
                                                 limits.FINDINGS - budget["findings"])
        budget["findings"] += len(matches)
        for rule, state in states.items():
            rule_states[rule].append(state)
        query = scope.expression
        group = query.args.get("group")
        projection = query.selects[0] if query.selects else None
        snippet = rendered(projection, "SELECT") if projection is not None else None
        scope_reports.append(StaticScope(
            scope_id, parent_id, scope.scope_type.name.lower(), tuple(dict.fromkeys(local_gaps[scope])),
            tuple(sorted(ids[item] for item in affected)), columns[scope],
            snippet,
            tuple(rendered(j, "JOIN") for j in query.args.get("joins") or ()),
            rendered(group, "GROUP BY") if group else None, states, observations,
            navigator.locate(projection, snippet) if snippet else None,
        ))
        counts = Counter()
        for match in matches:
            counts[match.rule] += 1
            advisory = match.evidence != Evidence.STRUCTURAL_FACT
            findings.append(Finding(
                f"{scope_id}/{match.rule}[{counts[match.rule]}]", match.rule, statement_id, scope_id,
                match.fragment, "medium" if advisory else "info",
                "conditional" if advisory else "high", match.evidence, match.assumptions,
                ("Static SQL establishes the expression shape. Catalog, data and intent remain unverified.",)
                if advisory else (("Expanded columns require catalog metadata.",) if match.rule == rules.STAR
                                  else ("Expression semantics do not establish the observed row impact.",)),
                match.consequence, match.verification, match.related,
                navigator.locate(match.node, match.fragment),
            ))

    gaps = (
        (Gap("unmodeled_session_context", detail="A preceding statement may change name resolution."),)
        if session_unknown else ()
    )
    limited = any(state in {"partial", "blocked"} for states in rule_states.values() for state in states)
    grain_unavailable = declared and "unsupported" in rule_states["declared_grain"]
    status = Status.INCOMPLETE if gaps or any(local_gaps.values()) or limited or grain_unavailable else Status.COMPLETED
    assessed = coverage(Coverage.COMPLETE)
    if source_gap or session_unknown:
        assessed["source_relations"] = Coverage.PARTIAL
    if column_gap or source_gap or session_unknown:
        assessed["column_references"] = Coverage.PARTIAL
    if source_gap or session_unknown or any(
        gap.code == "unbound_value" for gaps_in_scope in local_gaps.values() for gap in gaps_in_scope
    ):
        assessed["input_resolution"] = Coverage.PARTIAL
    for rule, states in rule_states.items():
        applicable = set(states) - {"not_applicable"}
        if not applicable:
            assessed[rule] = Coverage.NOT_APPLICABLE
        elif applicable == {"unsupported"}:
            assessed[rule] = Coverage.UNSUPPORTED
        elif applicable & {"partial", "blocked", "unsupported"}:
            assessed[rule] = Coverage.PARTIAL
    return RegionResult(
        Statement(statement_id, status, assessed, original, gaps, tuple(scope_reports), tuple(edges),
                  tuple(templates.values()), tuple(sorted(declared))),
        tuple(findings), frozenset(relations),
    )
