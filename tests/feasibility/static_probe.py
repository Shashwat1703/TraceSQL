"""T009-A probe for bounded, read-only Databricks SQL analysis."""

import argparse
import json
from pathlib import Path

from sqlglot import exp, parse_one, tokenize
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.scope import Scope, traverse_scope
from sqlglot.tokens import TokenType


DIALECT = "databricks"
BLOCK_STARTS = {"BEGIN", "DECLARE", "IF", "FOR", "WHILE", "LOOP", "REPEAT"}
COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)


def snippet(node):
    return node.sql(dialect=DIALECT, comments=False)


def gap(kind, fragment):
    return {"kind": kind, "fragment": fragment}


def statement_regions(sql):
    """Split a flat SQL script using dialect tokens and known delimiters."""
    tokens = tokenize(sql, read=DIALECT)
    start = 0
    depth = 0
    for index, token in enumerate(tokens):
        if index == start and token.token_type != TokenType.SEMICOLON:
            if token.token_type != TokenType.IDENTIFIER and token.text.upper() in BLOCK_STARTS:
                yield sql[token.start:], tokens[index:], False
                return
        if token.token_type in {TokenType.L_PAREN, TokenType.L_BRACE, TokenType.L_BRACKET}:
            depth += 1
        elif token.token_type in {TokenType.R_PAREN, TokenType.R_BRACE, TokenType.R_BRACKET}:
            depth = max(0, depth - 1)
        elif token.token_type == TokenType.SEMICOLON and depth == 0:
            if index > start:
                yield sql[tokens[start].start:token.start], tokens[start:index], True
            start = index + 1
    if start < len(tokens):
        yield sql[tokens[start].start:], tokens[start:], depth == 0


def relation_templates(sql, tokens):
    """Recognize only a simple, whole relation template after FROM or JOIN."""
    fragments = {}
    for index, token in enumerate(tokens):
        if token.token_type != TokenType.L_BRACE:
            continue
        next_tokens = tokens[index:index + 5]
        kinds = tuple(part.token_type for part in next_tokens)
        if kinds[:2] != (TokenType.L_BRACE, TokenType.L_BRACE):
            continue
        simple = kinds == (
            TokenType.L_BRACE, TokenType.L_BRACE, TokenType.VAR,
            TokenType.R_BRACE, TokenType.R_BRACE,
        )
        follows_relation_keyword = index > 0 and tokens[index - 1].token_type in {TokenType.FROM, TokenType.JOIN}
        qualified_part = index + 5 < len(tokens) and tokens[index + 5].token_type == TokenType.DOT
        if not simple or not follows_relation_keyword or qualified_part:
            end = next((part.end for part in tokens[index:] if part.token_type == TokenType.R_BRACE), token.end)
            if sql[end + 1:end + 2] == "}":
                end += 1
            return {}, gap("unsupported_template", sql[token.start:end + 1])
        name = next_tokens[2].text
        fragments[name] = sql[token.start:next_tokens[-1].end + 1]
    return fragments, None


def scope_paths(scopes):
    paths = {}
    for scope in reversed(scopes):
        if scope.parent is None:
            paths[scope] = "root"
            continue
        parent = paths[scope.parent]
        if scope.is_cte or scope.is_derived_table:
            kind = "cte" if scope.is_cte else "derived"
            wrapper = scope.expression.parent
            name = wrapper.alias if wrapper is not None else ""
            if name:
                paths[scope] = f"{parent}/{kind}[{name}]"
                continue
        kind = {"SET_OPERATION": "union", "DERIVED_TABLE": "derived"}.get(scope.scope_type.name, "subquery")
        siblings = [
            item for item in scopes
            if item.parent is scope.parent and item.scope_type == scope.scope_type
        ]
        paths[scope] = f"{parent}/{kind}[{siblings.index(scope) + 1}]"
    if len(set(paths.values())) != len(paths):
        raise OptimizeError("Ambiguous named scopes")
    return paths


def source_entry(source, paths, templates):
    if isinstance(source, Scope):
        if source not in paths:
            return "unresolved", snippet(source.expression), "unresolved_scope"
        return "scope", paths[source], None
    if isinstance(source, exp.Table) and isinstance(source.this, exp.Identifier):
        return "relation", ".".join(snippet(part) for part in source.parts), None
    expression = source.this if isinstance(source, exp.Table) else source
    if isinstance(expression, exp.Placeholder) and expression.args.get("widget"):
        inner = expression.this
        if isinstance(inner, exp.Placeholder) and inner.name in templates:
            return "unresolved", templates[inner.name], "relation_template"
    if isinstance(expression, exp.Anonymous) and expression.name.upper() == "IDENTIFIER":
        return "unresolved", snippet(expression), "identifier_parameter"
    return "unresolved", snippet(expression), "unsupported_relation"


def column_binding(column, scope, selected, entries, schema):
    local = entries[scope]
    if column.db or column.catalog:
        return None, False, "multipart_column"
    if column.table:
        if column.table in local:
            return local[column.table]["target"], False, None
        enclosing = scope
        while enclosing.can_be_correlated and enclosing.parent is not None:
            enclosing = enclosing.parent
            if column.table in entries[enclosing]:
                return entries[enclosing][column.table]["target"], True, None
        return None, False, "unknown_qualifier"

    candidates = []
    unknown_schema = False
    for alias, (_, source) in selected[scope].items():
        entry = local.get(alias)
        if entry is None:
            unknown_schema = True
            continue
        columns = schema.get(entry["target"])
        if isinstance(source, Scope):
            projected = source.outer_columns or source.expression.named_selects
            if "*" not in projected and projected:
                columns = projected
        if columns is None:
            unknown_schema = True
        elif column.name in columns:
            candidates.append(entry["target"])
    if len(candidates) > 1:
        return None, False, "ambiguous_column"
    if unknown_schema:
        return None, False, "unknown_schema"
    if len(candidates) == 1:
        return candidates[0], False, None
    return None, False, "unknown_column"


def reachable_gaps(scope, dependencies, local_gaps):
    visited = {scope}
    pending = list(dependencies[scope])
    affected = set()
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        if local_gaps[current]:
            affected.add(current)
        pending.extend(dependencies[current])
    return affected


def finding(rule, scope, fragment, evidence, consequence, verify, related=""):
    return {
        "rule": rule, "scope": scope, "fragment": snippet(fragment), "evidence": evidence,
        "location": "statement and scope", "related": related,
        "severity": "medium" if evidence == "conditional risk" else "info",
        "confidence": "matched supported expression",
        "consequence": consequence, "verify": verify,
    }


def conjuncts(expression):
    expression = expression.unnest()
    if isinstance(expression, exp.And):
        yield from conjuncts(expression.left)
        yield from conjuncts(expression.right)
    else:
        yield expression


def scope_findings(scope, path, entries, unique_keys, allow_risks):
    query = scope.expression
    if not isinstance(query, exp.Select):
        return []
    found = [
        finding("select_star", path, item, "structural fact",
                "Projection depends on the available input columns.", "Confirm the expanded projection with its schema.")
        for item in query.selects if item.is_star
    ]
    if not allow_risks:
        return found

    left = query.args.get("from_")
    prior = {left.this.alias_or_name} if left and left.this is not None else set()
    sums = [
        node for node in scope.find_all(exp.Sum)
        if isinstance(node.this, exp.Column) and node.find_ancestor(exp.Window) is None
    ]
    where = query.args.get("where")
    for join in query.args.get("joins") or []:
        right = join.this.alias_or_name
        on = join.args.get("on")
        if join.side == "LEFT" and where and right in entries:
            for predicate in conjuncts(where.this):
                if isinstance(predicate, COMPARISONS):
                    for column, literal in ((predicate.left, predicate.right), (predicate.right, predicate.left)):
                        if isinstance(column, exp.Column) and column.table == right and isinstance(literal, exp.Literal):
                            found.append(finding(
                                "outer_join_null_rejection", path, predicate, "conditional risk",
                                "This predicate can exclude NULL-extended rows from the LEFT JOIN.",
                                "Compare unmatched keys before the WHERE filter.", snippet(join),
                            ))
        if (
            join.side in {"", "LEFT"} and join.kind in {"", "INNER", "OUTER"}
            and isinstance(on, exp.EQ) and isinstance(on.left, exp.Column) and isinstance(on.right, exp.Column)
            and right in entries
        ):
            match_keys = [(key, other) for key, other in ((on.left, on.right), (on.right, on.left))
                          if key.table == right and other.table in prior]
            measures = [measure for measure in sums if measure.this.table in prior]
            if match_keys and measures:
                key = match_keys[0][0].name
                target = entries[right]["target"]
                if entries[right]["kind"] != "relation" or key not in unique_keys.get(target, ()):
                    found.append(finding(
                        "join_fanout", path, join, "conditional risk",
                        "Repeated matches on the joined side can repeat values entering SUM.",
                        "Count matching partners per join key and compare contributions.",
                        ", ".join(snippet(measure) for measure in measures),
                    ))
        prior.add(right)
    return found


def analyze_query(tree, templates, schema, unique_keys):
    scopes = traverse_scope(tree)
    paths = scope_paths(scopes)
    selected = {scope: scope.selected_sources for scope in scopes}
    dependencies = {scope: set() for scope in scopes}
    local_gaps = {scope: [] for scope in scopes}
    entries = {scope: {} for scope in scopes}
    for scope in scopes:
        dependencies[scope].update(scope.subquery_scopes)
        dependencies[scope].update(scope.set_operation_scopes)
        for join in scope.expression.args.get("joins") or []:
            if join.is_semi_or_anti_join:
                local_gaps[scope].append(gap("unsupported_join", snippet(join)))
        for alias, (reference, source) in selected[scope].items():
            kind, target, reason = source_entry(source, paths, templates)
            label = (reference.alias or target) if reason else alias
            entries[scope][label] = {"kind": kind, "target": target}
            if reason:
                local_gaps[scope].append(gap(reason, target))
            if kind == "scope":
                dependencies[scope].add(source)

    reports = {}
    for scope in scopes:
        correlated = {}
        bindings = {}
        for placeholder in scope.find_all(exp.Placeholder):
            if not placeholder.args.get("widget") and placeholder.find_ancestor(exp.Table) is None:
                local_gaps[scope].append(gap("unbound_value", snippet(placeholder)))
        for column in scope.find_all(exp.Column):
            if column.is_star:
                continue
            reference = snippet(column)
            target, outer, reason = column_binding(column, scope, selected, entries, schema)
            if reason:
                local_gaps[scope].append(gap(reason, reference))
            elif outer:
                correlated[reference] = target
            else:
                bindings[reference] = target
        reports[paths[scope]] = {
            "sources": entries[scope], "gaps": local_gaps[scope],
            "bindings": bindings, "correlated": correlated,
        }

    findings = []
    for scope in scopes:
        path = paths[scope]
        affected = reachable_gaps(scope, dependencies, local_gaps)
        reports[path]["dependency_gaps"] = sorted(paths[item] for item in affected)
        allow_risks = all(
            item["kind"] == "unbound_value"
            for dependency in affected | {scope}
            for item in local_gaps[dependency]
        )
        findings.extend(scope_findings(scope, path, entries[scope], unique_keys, allow_risks))
    physical = sorted({
        entry["target"] for sources in entries.values() for entry in sources.values()
        if entry["kind"] == "relation"
    })
    return {
        "status": "partial" if any(local_gaps.values()) else "complete",
        "physical_sources": physical, "scopes": reports, "findings": findings,
        "constructs": sorted({type(node).__name__ for node in tree.walk()}),
    }


def analyze(sql, *, schema=None, unique_keys=None):
    report = {"dialect": DIALECT, "statements": []}
    session_unknown = False
    try:
        regions = list(statement_regions(sql))
    except TokenError as error:
        report["statements"].append({
            "statement": 1, "status": "unsupported", "gaps": [gap("token_error", str(error))],
            "physical_sources": [], "scopes": {}, "findings": [],
        })
        return report
    for number, (region, tokens, boundary_known) in enumerate(regions, 1):
        statement = {"statement": number, "status": "unsupported", "gaps": [],
                     "physical_sources": [], "scopes": {}, "findings": []}
        report["statements"].append(statement)
        if not boundary_known:
            statement["gaps"].append(gap("unmodeled_statement_boundary", region[:120]))
            continue
        templates, problem = relation_templates(sql, tokens)
        if problem:
            statement["gaps"].append(problem)
            continue
        try:
            tree = parse_one(region, read=DIALECT)
            with_ = tree.args.get("with_")
            if not isinstance(tree, (exp.Select, exp.SetOperation)) or (with_ and with_.recursive):
                statement["gaps"].append(gap("unsupported_statement", snippet(tree)))
                session_unknown = True
                continue
            statement.update(analyze_query(tree, templates, schema or {}, unique_keys or {}))
            if session_unknown:
                statement["status"] = "partial"
                statement["gaps"].append(gap("unmodeled_session_context", "Preceding unsupported statement"))
                statement["findings"] = [
                    item for item in statement["findings"] if item["evidence"] == "structural fact"
                ]
        except ParseError as error:
            statement["gaps"].append(gap("parse_error", error.errors[0]["description"]))
        except OptimizeError as error:
            statement["gaps"].append(gap("unsupported_scope", str(error)))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--schema", type=Path)
    args = parser.parse_args()
    sql = args.fixture.read_bytes().decode("utf-8")
    schema = json.loads(args.schema.read_text(encoding="utf-8")) if args.schema else None
    print(json.dumps(analyze(sql, schema=schema), indent=2, sort_keys=True))
