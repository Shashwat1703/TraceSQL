"""Admit and bind the supported DuckDB grammar against a typed snapshot."""

from dataclasses import dataclass
import re
from string import ascii_lowercase, ascii_uppercase

from sqlglot import Dialect, exp
from sqlglot.tokens import TokenType
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.scope import Scope, traverse_scope

from .native_report import Column
from .planner_limits import PlannerLimits, bound
from .native_sql import Unparsed, Unsupported, allowed_args, check_table, render, require
from .syntax import duckdb_parse


OUTPUT = ""  # CTE names are nonempty, so this identifies the outer SELECT.
NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
ASCII_FOLD = str.maketrans(ascii_uppercase, ascii_lowercase)


def identifier_key(name: str) -> str:
    return name.translate(ASCII_FOLD)


class ScopeUnsupported(Unsupported):
    def __init__(self, scope: str, message: str):
        super().__init__(message)
        self.scope = scope


@dataclass(frozen=True)
class BusinessKey:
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
    output_key_index: int | None
    dependencies: tuple[str, ...]
    ancestors: tuple[str, ...]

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
    require(isinstance(value, exp.Identifier), "Use an explicit identifier.")
    name = value.name
    quoted = value.args.get("quoted") and name and name.isascii() and name.isprintable() and "." not in name
    require(bool(quoted or NAME.fullmatch(name)), "Use plain ASCII names or quoted printable ASCII names without dots.")
    return value.name


def indices_for(sources):
    fields = ((source.alias, col.name) for source in sources for col in source.columns)
    return {
        (identifier_key(alias), identifier_key(name)): index for index, (alias, name) in enumerate(fields)
    }


def bind_column(node, sources):
    require(type(node) is exp.Column and allowed_args(node, "this", "table"), "Use explicit column references.")
    name = identifier_key(simple_name(node.this))
    require(node.table or len(sources) == 1, "Qualify every column in joined scopes.")
    alias = identifier_key(simple_name(node.args["table"]) if node.table else sources[0].alias)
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
    require(isinstance(selected, exp.Table) and identifier_key(name) in schemas,
            "Use a registered source relation or an earlier visible CTE.")
    relation = schemas[identifier_key(name)]
    key_index = None
    if source_key and identifier_key(name) == identifier_key(source_key.relation):
        key_index = next(i for i, col in enumerate(relation.columns)
                         if identifier_key(col.name) == identifier_key(source_key.column))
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
    require(len(set(map(identifier_key, names))) == len(names), "Projection aliases must be unique.")
    if output_aliases:
        require(len(output_aliases) == len(names), "Supply a complete CTE column alias list.")
        names = list(output_aliases)
    require(len(set(map(identifier_key, names))) == len(names), "CTE output aliases must be unique.")
    return slots, tuple(Column(name, kind) for name, kind in zip(names, types, strict=True))


def bind_scope(query, scope, name, output_aliases, names_by_expression, resolved, schemas, source_key, limits):
    require(allowed_args(query, "expressions", "from_", "joins", "where", "group", "with_"),
            "Unsupported SELECT modifier. DISTINCT, ordering and windowing are outside this profile.")
    from_ = query.args.get("from_")
    require(from_ is not None and allowed_args(from_, "this"), "Use a named initial input.")
    nodes = query.args.get("joins") or ()
    bound(limits, "joins_per_scope", len(nodes))
    tables = (from_.this, *(node.this for node in nodes))
    for table in tables:
        check_table(table)
    require(len({identifier_key(table.alias_or_name) for table in tables}) == len(tables),
            "Input aliases must be unique.")
    selected = scope.selected_sources
    require(set(selected) == {identifier_key(table.alias_or_name) for table in tables},
            "SQLGlot did not resolve each local input.")
    sources = tuple(bind_input(table, selected[identifier_key(table.alias_or_name)][1], names_by_expression, resolved,
                               schemas, source_key) for table in tables)
    input_columns = tuple(col for source in sources for col in source.columns)
    bound(limits, "columns", len(input_columns))
    joins = tuple(bind_join(node, sources[:index]) for index, node in enumerate(nodes, start=2))
    where = query.args.get("where")
    predicate = bind_filter(where, sources, input_columns) if where is not None else None
    grouped = query.args.get("group") is not None
    slots, columns = bind_projection(query, sources, input_columns, output_aliases)
    bound(limits, "columns", len(columns))
    dependencies = tuple(dict.fromkeys(source.name for source in sources if source.cte))
    ancestors = {ancestor for dep in dependencies for ancestor in (*resolved[dep].ancestors, dep)}
    matches = [i for i, slot in enumerate(slots) if slot == sources[0].key_index]
    key_index = matches[0] if len(matches) == 1 and not grouped else None
    return QueryScope(name, sources[0], joins, predicate, slots, columns, grouped,
                      key_index, dependencies, tuple(dep for dep in resolved if dep in ancestors))


def parse(sql: str, limits: PlannerLimits) -> exp.Select:
    """Stop large/deep inputs before recursive parser and AST operations where possible."""
    bound(limits, "sql_chars", len(sql))
    depth = 0
    try:
        tokens = Dialect.get_or_raise("duckdb").tokenize(sql)
        bound(limits, "tokens", len(tokens))
        for token in tokens:
            if token.token_type in (TokenType.L_PAREN, TokenType.L_BRACKET, TokenType.L_BRACE):
                depth += 1
                bound(limits, "syntax_depth", depth)
            elif token.token_type in (TokenType.R_PAREN, TokenType.R_BRACKET, TokenType.R_BRACE):
                depth = max(0, depth - 1)
        statements = duckdb_parse(sql, tokens)
    except (ParseError, TokenError, RecursionError) as error:
        raise Unparsed("DuckDB-dialect parse failed. Supply one supported SELECT.") from error
    require(len(statements) == 1 and type(statements[0]) is exp.Select, "Use one native SELECT.")
    tree = statements[0]
    for node in tree.walk():
        bound(limits, "syntax_depth", node.depth)
    return tree


def bind(sql, root, relations, source_key: BusinessKey | None, limits: PlannerLimits) -> Plan:
    with_ = root.args.get("with_")
    definitions = tuple(with_.expressions) if with_ is not None else ()
    require(with_ is None or allowed_args(with_, "expressions"), "Recursive or modified WITH is unsupported.")
    bound(limits, "ctes", len(definitions))
    schemas = {identifier_key(relation.name): relation for relation in relations}
    if source_key is not None:
        relation = schemas.get(identifier_key(source_key.relation))
        require(relation is not None and any(identifier_key(col.name) == identifier_key(source_key.column)
                and col.logical_type == "VARCHAR" for col in relation.columns),
                "Declare a VARCHAR business key on a registered relation.")
    ctes = {}
    folded = set(schemas)
    for cte in definitions:
        # SQLGlot stores AS NOT MATERIALIZED as False, distinct from an absent modifier.
        require(cte.args.get("materialized") is None
                and type(cte.this) is exp.Select and cte.this.args.get("with_") is None
                and allowed_args(cte, "this", "alias"), "Nested or modified CTE definitions are unsupported.")
        name = simple_name(cte.args["alias"].this)
        require(identifier_key(name) not in folded, "CTE name shadowing and case-fold collisions are unsupported.")
        folded.add(identifier_key(name))
        ctes[name] = cte
    require(sum(1 for _ in root.find_all(exp.Select)) == len(ctes) + 1,
            "Nested and correlated SELECT scopes are unsupported.")

    try:
        # Fold ASCII identifiers only on the scope-discovery copy. Original AST names
        # still determine aliases and emitted SQL. Literals are never folded.
        discovery = root.copy()
        for identifier in discovery.find_all(exp.Identifier):
            identifier.set("this", identifier_key(simple_name(identifier)))
        discovery_ctes = discovery.args["with_"].expressions if ctes else ()
        expected = {id(cte.this): name for name, cte in zip(ctes, discovery_ctes, strict=True)}
        expected[id(discovery)] = OUTPUT
        scopes = traverse_scope(discovery)
        require(len(scopes) == len(expected) and all(id(scope.expression) in expected for scope in scopes),
                "SQLGlot found unsupported scope kinds.")
        resolved = {}
        for scope in scopes:
            name = expected[id(scope.expression)]
            aliases = tuple(simple_name(col) for col in ctes[name].args["alias"].columns) if name else ()
            query = ctes[name].this if name else root
            try:
                resolved[name] = bind_scope(query, scope, name, aliases, expected, resolved, schemas, source_key, limits)
            except Unsupported as error:
                raise ScopeUnsupported(name, str(error)) from error
    except (OptimizeError, RecursionError) as error:
        raise Unsupported("Scope discovery found ambiguous or excessively nested inputs.") from error
    return Plan(sql, tuple(resolved.values()), tuple((name, render(cte)) for name, cte in ctes.items()))
