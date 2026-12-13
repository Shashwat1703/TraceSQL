"""T010-D binding and logical plans for a bounded DuckDB SELECT profile."""

from dataclasses import dataclass
import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.scope import Scope, traverse_scope

from tracesql.native_report import Column
from tracesql.native_sql import Unsupported, allowed_args, check_table, render, require


OUTPUT = ""  # CTE names are nonempty, so this identifies the outer SELECT.
MAX_COLUMNS = 32
NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")


@dataclass(frozen=True)
class SourceKey:
    relation: str
    column: str


@dataclass(frozen=True)
class Input:
    name: str
    alias: str
    cte: bool
    sql: str
    columns: tuple[Column, ...]
    key_index: int | None


@dataclass(frozen=True)
class Join:
    right: Input
    kind: str
    left_column: int
    right_column: int   # Index within the right input only.
    sql: str


@dataclass(frozen=True)
class Filter:
    column: int
    value: str
    sql: str


@dataclass(frozen=True)
class QueryScope:
    id: str
    first: Input
    joins: tuple[Join, ...]
    predicate: Filter | None
    projection: tuple[int, ...]
    columns: tuple[Column, ...]
    grouped: bool
    distinct: bool
    output_key_index: int | None
    dependencies: tuple[str, ...]
    ancestors: tuple[str, ...]
    gaps: tuple[str, ...]

    @property
    def inputs(self) -> tuple[Input, ...]:
        return (self.first, *(join.right for join in self.joins))


@dataclass(frozen=True)
class Plan:
    original_sql: str
    scopes: tuple[QueryScope, ...]  # Dependency order. The final scope is the outer SELECT.
    cte_definitions: tuple[tuple[str, str], ...]

    @property
    def active(self) -> frozenset[str]:
        return frozenset((*self.scopes[-1].ancestors, OUTPUT))


def simple_name(value):
    require(isinstance(value, exp.Identifier) and NAME.fullmatch(value.name),
            "Use plain ASCII identifiers in the experimental profile.")
    return value.name


def indices_for(sources):
    fields = ((source.alias, col.name) for source in sources for col in source.columns)
    return {
        (alias.lower(), name.lower()): index for index, (alias, name) in enumerate(fields)
    }


def bind_column(node, sources):
    require(type(node) is exp.Column and allowed_args(node, "this", "table"), "Use explicit column references.")
    name = simple_name(node.this).lower()
    require(node.table or len(sources) == 1, "Qualify every column in joined scopes.")
    alias = simple_name(node.args["table"]).lower() if node.table else sources[0].alias.lower()
    index = indices_for(sources).get((alias, name))
    require(index is not None, "Column is unresolved or references a later JOIN input.")
    return index


def bind_input(table, selected, names_by_expression, bound, schemas, source_key):
    check_table(table)
    name = simple_name(table.this)
    alias_node = table.args.get("alias")
    alias = simple_name(alias_node.this) if alias_node else name
    if isinstance(selected, Scope):
        cte = names_by_expression.get(id(selected.expression))
        require(cte in bound, "CTE reference must resolve to an earlier top-level definition.")
        target = bound[cte]
        return Input(cte, alias, True, render(table), target.columns, target.output_key_index)
    require(isinstance(selected, exp.Table) and name.lower() in schemas,
            "Use a registered source relation or an earlier CTE with matching spelling.")
    relation = schemas[name.lower()]
    key_index = None
    if source_key and name.lower() == source_key.relation.lower():
        key_index = next(i for i, col in enumerate(relation.columns) if col.name.lower() == source_key.column.lower())
    return Input(relation.name, alias, False, render(table), relation.columns, key_index)


def bind_join(node, sources):
    require((node.side, node.kind) in {("", ""), ("", "INNER"), ("LEFT", ""), ("LEFT", "OUTER")}
            and allowed_args(node, "this", "on", "side", "kind"), "Use ordinary INNER or LEFT JOIN with ON.")
    on = node.args.get("on")
    require(type(on) is exp.EQ and allowed_args(on, "this", "expression"), "JOIN supports one ordinary equality.")
    indices = sorted((bind_column(on.left, sources), bind_column(on.right, sources)))
    left, right = indices
    width = sum(len(source.columns) for source in sources[:-1])
    columns = [col for source in sources for col in source.columns]
    require(left < width <= right and columns[left].logical_type == columns[right].logical_type,
            "JOIN must compare the new right input with the existing prefix using identical logical types.")
    return Join(sources[-1], "left" if node.side else "inner", left, right - width, render(node))


def bind_filter(where, sources, input_columns):
    node = where.this
    require(type(node) is exp.EQ and allowed_args(node, "this", "expression")
            and type(node.expression) is exp.Literal and node.expression.is_string,
            "WHERE supports VARCHAR column equality to a string literal.")
    index = bind_column(node.this, sources)
    require(input_columns[index].logical_type == "VARCHAR", "WHERE comparison column must be VARCHAR.")
    return Filter(index, node.expression.this, render(where))


def bind_projection(query, sources, input_columns, output_aliases):
    group = query.args.get("group")
    selected = tuple(item.unalias() for item in query.selects)
    require(bool(selected), "Use an explicit nonempty projection.")
    if group is not None:
        aggregate = selected[-1]
        require(group.expressions and allowed_args(group, "expressions")
                and type(aggregate) is exp.Sum and allowed_args(aggregate, "this")
                and type(query.selects[-1]) is exp.Alias,
                "Use explicit group columns followed by one aliased DECIMAL SUM.")
        group_slots = tuple(bind_column(item, sources) for item in group.expressions)
        retained = tuple(bind_column(item, sources) for item in selected[:-1])
        require(retained == group_slots and len(set(group_slots)) == len(group_slots),
                "Project each distinct GROUP BY column in the same order.")
        slots = (*retained, bind_column(aggregate.this, sources))
    else:
        slots = tuple(bind_column(item, sources) for item in selected)
    types = [input_columns[index].logical_type for index in slots]
    if group is not None:
        require(types[-1].startswith("DECIMAL("), "Use an exact DECIMAL input for SUM.")
        types[-1] = "DECIMAL(38," + types[-1].split(",")[1]
    names = []
    for item, slot in zip(query.selects, slots, strict=True):
        names.append(simple_name(item.args["alias"]) if type(item) is exp.Alias else input_columns[slot].name)
    require(len(set(map(str.lower, names))) == len(names), "Projection aliases must be unique.")
    if output_aliases:
        require(len(output_aliases) == len(names), "Supply a complete CTE column alias list.")
        names = list(output_aliases)
    require(len(set(map(str.lower, names))) == len(names), "CTE output aliases must be unique.")
    return slots, tuple(Column(name, kind) for name, kind in zip(names, types, strict=True))


def bind_scope(scope, name, output_aliases, names_by_expression, bound, schemas, source_key):
    query = scope.expression
    require(allowed_args(query, "expressions", "from_", "joins", "where", "group", "distinct", "with_"),
            "Unsupported SELECT modifier.")
    from_ = query.args.get("from_")
    require(from_ is not None and allowed_args(from_, "this"), "Use a named initial input.")
    nodes = query.args.get("joins") or ()
    require(len(nodes) <= 3, "Join limit exceeded (3 per scope).")
    tables = (from_.this, *(node.this for node in nodes))
    for table in tables:
        check_table(table)
    require(len({table.alias_or_name.lower() for table in tables}) == len(tables),
            "Input aliases must be unique.")
    selected = scope.selected_sources
    require(len(selected) == len(tables), "SQLGlot did not resolve each local input.")
    sources = tuple(bind_input(table, selected[table.alias_or_name][1], names_by_expression, bound,
                               schemas, source_key) for table in tables)
    input_columns = tuple(col for source in sources for col in source.columns)
    require(len(input_columns) <= MAX_COLUMNS, "Logical prefix width limit exceeded.")
    joins = tuple(bind_join(node, sources[:index]) for index, node in enumerate(nodes, start=2))
    where = query.args.get("where")
    predicate = bind_filter(where, sources, input_columns) if where is not None else None
    distinct = query.args.get("distinct")
    grouped = query.args.get("group") is not None
    require(distinct is None or (allowed_args(distinct) and not grouped),
            "Only simple DISTINCT is eligible for an unchanged baseline with partial analysis.")
    slots, columns = bind_projection(query, sources, input_columns, output_aliases)
    require(len(columns) <= MAX_COLUMNS, "Projection width limit exceeded.")
    dependencies = tuple(dict.fromkeys(source.name for source in sources if source.cte))
    ancestors = {ancestor for dep in dependencies for ancestor in (*bound[dep].ancestors, dep)}
    gaps = ("unsupported_distinct",) if distinct is not None else ()
    gaps += tuple(f"unsupported_dependency:{dep}" for dep in dependencies if bound[dep].gaps)
    matches = [i for i, slot in enumerate(slots) if slot == sources[0].key_index]
    key_index = matches[0] if len(matches) == 1 and not (gaps or grouped) else None
    return QueryScope(name, sources[0], joins, predicate, slots, columns, grouped, distinct is not None,
                      key_index, dependencies, tuple(dep for dep in bound if dep in ancestors), gaps)


def bind(sql, relations, source_key=None):
    """Resolve the graph on the bound native profile without utilizing the static report as an oracle."""
    require(len(sql) <= 16_384, "SQL text limit exceeded.")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except (ParseError, TokenError, RecursionError) as error:
        raise Unsupported("DuckDB-dialect parse failed or exceeded nesting limits.") from error
    require(len(statements) == 1 and type(statements[0]) is exp.Select, "Use one native SELECT.")
    root = statements[0]
    with_ = root.args.get("with_")
    definitions = tuple(with_.expressions) if with_ is not None else ()
    require(with_ is None or allowed_args(with_, "expressions"), "Recursive or modified WITH is unsupported.")
    require(len(definitions) <= 8, "CTE limit exceeded (8).")
    schemas = {relation.name.lower(): relation for relation in relations}
    if source_key is not None:
        relation = schemas.get(source_key.relation.lower())
        require(relation is not None and any(col.name.lower() == source_key.column.lower()
                and col.logical_type == "VARCHAR" for col in relation.columns),
                "Declare a VARCHAR business key on a registered relation.")
    ctes = {}
    for cte in definitions:
        require(type(cte.this) is exp.Select and cte.this.args.get("with_") is None
                and allowed_args(cte, "this", "alias"), "Nested or modified CTE definitions are unsupported.")
        name = simple_name(cte.args["alias"].this)
        require(name.lower() not in schemas and all(name.lower() != old.lower() for old in ctes),
                "CTE name shadowing and duplicate definitions are unsupported.")
        ctes[name] = cte
    expected = {id(cte.this): name for name, cte in ctes.items()} | {id(root): OUTPUT}
    require(sum(1 for _ in root.find_all(exp.Select)) == len(expected),
            "Nested and correlated SELECT scopes are unsupported.")
    try:
        scopes = traverse_scope(root)
        require(len(scopes) == len(expected) and all(id(scope.expression) in expected for scope in scopes),
                "SQLGlot found unsupported scope kinds.")
        bound = {}
        for scope in scopes:
            name = expected[id(scope.expression)]
            list_aliases = tuple(simple_name(col) for col in ctes[name].args["alias"].columns) if name else ()
            bound[name] = bind_scope(scope, name, list_aliases, expected, bound, schemas, source_key)
    except (OptimizeError, RecursionError) as error:
        raise Unsupported("Scope discovery found ambiguous or excessively nested inputs.") from error
    return Plan(sql, tuple(bound.values()), tuple((name, render(cte)) for name, cte in ctes.items()))
