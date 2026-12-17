"""Bounded DuckDB query grammar and independent sibling generation."""

from dataclasses import dataclass
from typing import Literal

from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

from .syntax import duckdb_parse


class Unsupported(ValueError):
    """SQL falls outside the instrumented profile."""

    parsed = True


class Unparsed(Unsupported):
    parsed = False


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Unsupported(reason)


def render(node: exp.Expr) -> str:
    return node.sql(dialect="duckdb", comments=False, identify=True)


def allowed_args(node: exp.Expr, *names: str) -> bool:
    return all(key in names or not value for key, value in node.args.items())


def check_table(table: exp.Expr) -> None:
    require(
        isinstance(table, exp.Table) and isinstance(table.this, exp.Identifier)
        and not table.alias_column_names and allowed_args(table, "this", "alias"),
        "Use a plain registered table name with an optional alias.",
    )


@dataclass(frozen=True)
class NativePlan:
    shape: Literal["grouped_sum", "projection_filter"]
    left_name: str
    right_name: str | None
    join_kind: str | None
    has_predicate: bool
    ordered: bool
    field_types: tuple[str, ...]
    siblings: dict[str, str]


def plan_sql(sql: str, business_key: str, relations: dict[str, dict[str, str]]) -> NativePlan:
    try:
        statements = duckdb_parse(sql)
    except (ParseError, TokenError) as error:
        raise Unparsed("SQLGlot could not parse the SQL in DuckDB mode.") from error
    require(len(statements) == 1 and isinstance(statements[0], exp.Select), "Use exactly one SELECT.")
    query = statements[0]
    require(allowed_args(query, "expressions", "from_", "joins", "where", "group", "order"),
            "Unsupported SELECT modifier.")
    source = query.args.get("from_")
    require(source is not None and allowed_args(source, "this"), "Use one registered left input.")
    left = source.this
    check_table(left)
    joins = query.args.get("joins") or []
    require(len(joins) <= 1, "Use at most one equijoin.")
    join = next(iter(joins), None)
    tables = [left]
    join_kind = None
    if join is not None:
        check_table(join.this)
        require((join.side, join.kind) in {("", ""), ("", "INNER"), ("LEFT", ""), ("LEFT", "OUTER")}
                and allowed_args(join, "this", "on", "side", "kind"), "Use ordinary INNER or LEFT JOIN.")
        tables.append(join.this)
        join_kind = "left" if join.side else "inner"
    require(all(table.name in relations for table in tables), "Use registered table names as declared.")
    aliases = {table.alias_or_name: relations[table.name] for table in tables}
    require(len({alias.lower() for alias in aliases}) == len(tables), "Use distinct input aliases.")
    require(relations[left.name].get(business_key) == "VARCHAR", "Declare a VARCHAR key on the left input.")

    def column_type(column: exp.Expr) -> str:
        require(isinstance(column, exp.Column) and isinstance(column.this, exp.Identifier)
                and allowed_args(column, "this", "table"), "Use simple column references.")
        require(bool(column.table) or join is None, "Qualify columns in joined queries.")
        schema = aliases.get(column.table or left.alias_or_name, {})
        require(column.name in schema, "Use columns and aliases as declared.")
        return schema[column.name]

    where = query.args.get("where")
    if where is not None:
        predicate = where.this
        require(type(predicate) is exp.EQ and allowed_args(predicate, "this", "expression")
                and isinstance(predicate.expression, exp.Literal) and predicate.expression.is_string
                and column_type(predicate.this) == "VARCHAR", "WHERE supports a text column equal to a string literal.")

    grouping = query.args.get("group")
    order = query.args.get("order")
    projection = query.selects
    require(bool(projection), "Provide explicit output columns.")
    projected = [item.unalias() for item in projection]
    if grouping is None:
        require(join is None and order is None, "Projection/filter supports one input and no ORDER BY.")
        fields = projected
        field_types = tuple(column_type(item) for item in fields)
        shape = "projection_filter"
    else:
        groups = grouping.expressions
        require(bool(groups) and allowed_args(grouping, "expressions"), "Use explicit grouping expressions.")
        group_types = tuple(group_type(item, column_type) for item in groups)
        aggregate = projected[-1]
        require(projected[:-1] == groups and len(set(groups)) == len(groups)
                and type(aggregate) is exp.Sum and allowed_args(aggregate, "this"),
                "Project distinct group expressions followed by one SUM.")
        measure = aggregate.this
        measure_type = column_type(measure)
        require(measure_type.startswith("DECIMAL("), "SUM requires an exact DECIMAL column.")
        if order is not None:
            require(allowed_args(order, "expressions") and [item.this for item in order.expressions] == groups
                    and all(type(item) is exp.Ordered and allowed_args(item, "this", "desc", "nulls_first")
                            for item in order.expressions), "Order by the full group list in projection order.")
            for item in projection:
                if isinstance(item, exp.Alias):
                    require(not any(isinstance(group, exp.Column) and not group.table
                                    and group.name.lower() == item.alias.lower() and group != item.this
                                    for group in groups), "An output alias shadows an ordering column.")
        fields = [*groups, measure]
        field_types = (*group_types, measure_type)
        shape = "grouped_sum"

    key_sql = render(exp.column(business_key, table=left.alias_or_name, quoted=True))
    from_sql = render(source)
    siblings = {}
    if join is not None:
        on = join.args.get("on")
        require(type(on) is exp.EQ and allowed_args(on, "this", "expression")
                and column_type(on.left) == column_type(on.right)
                and {on.left.table, on.right.table} == set(aliases),
                "Join two qualified columns of the same registered type with ordinary equality.")
        left_key, right_key = (on.left, on.right) if on.left.table == left.alias_or_name else (on.right, on.left)
        siblings["input"] = f"SELECT {key_sql}, {render(left_key)} {from_sql}"
        siblings["right_input"] = f"SELECT {render(right_key)} FROM {render(join.this)}"
        partners = join.copy()
        partners.set("side", "LEFT")
        partners.set("kind", None)
        siblings["partners"] = (
            f"SELECT {key_sql}, {render(right_key)} IS NOT NULL {from_sql} {render(partners)}"
        )
        from_sql += " " + render(join)
    else:
        siblings["input"] = f"SELECT {key_sql} {from_sql}"
    values = ", ".join([key_sql, *(render(item) for item in fields)])
    predicate_sql = render(where.this) if where is not None else "TRUE"
    siblings["before_filter"] = f"SELECT {values}, ({predicate_sql}) {from_sql}"
    siblings["output"] = f"SELECT {values} {from_sql}" + (f" {render(where)}" if where is not None else "")
    return NativePlan(shape, left.name, join.this.name if join is not None else None,
                      join_kind, where is not None, order is not None, field_types, siblings)


def group_type(item, column_type) -> str:
    if isinstance(item, exp.Column):
        kind = column_type(item)
        require(kind in {"DATE", "VARCHAR"}, "Group columns must be DATE or VARCHAR.")
        return kind
    require(type(item) is exp.Cast and isinstance(item.to, exp.DataType)
            and item.to.this == exp.DataType.Type.DATE and allowed_args(item, "this", "to"),
            "Use a group column or month truncated to DATE.")
    truncation = item.this
    require(type(truncation) is exp.TimestampTrunc and truncation.args["unit"].name == "MONTH"
            and allowed_args(truncation, "this", "unit") and column_type(truncation.this) == "DATE",
            "Month truncation requires a DATE input.")
    return "DATE"
