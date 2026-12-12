"""Local T009-B experiment. Use only trusted, synthetic in-memory test snapshots."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, localcontext

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from sqlglot.optimizer.scope import build_scope


class Unsupported(ValueError):
    """This query has no verified diagnostic rewrite in the probe."""


@dataclass
class Result:
    columns: tuple
    rows: list


def read_result(connection, sql):
    cursor = connection.execute(sql)
    return Result(tuple((c[0], str(c[1])) for c in cursor.description), cursor.fetchall())


def require(condition, reason):
    if not condition:
        raise Unsupported(reason)


def render(expression):
    return expression.sql(dialect="duckdb", comments=False, identify=True)


def check_table(table):
    require(isinstance(table, exp.Table) and isinstance(table.this, exp.Identifier), "plain table required")
    require(not table.db and not table.catalog, "only local unqualified tables")
    require(not table.alias_column_names, "column alias list")
    require(all(k in {"this", "alias"} or not v for k, v in table.args.items()), "table modifier")


def check_group(item):
    if isinstance(item, exp.Column):
        return
    require(type(item) is exp.Cast and item.to.this == exp.DataType.Type.DATE, "group expression")
    trunc = item.this
    require(isinstance(trunc, exp.TimestampTrunc) and trunc.args["unit"].name == "MONTH"
            and isinstance(trunc.this, exp.Column), "only month-to-DATE truncation")


def validate(connection, sql, key):
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except ParseError as error:
        raise Unsupported("unparsed query") from error
    require(len(statements) == 1 and isinstance(statements[0], exp.Select), "one SELECT")
    query = statements[0]
    allowed = {"expressions", "from_", "joins", "where", "group", "order"}
    require(all(k in allowed or not v for k, v in query.args.items()), "unsupported SELECT modifier")
    require(not query.find(exp.Star, exp.Window, exp.Subquery, exp.Placeholder, exp.Parameter),
            "star/window/nested/parameter")
    source = query.args.get("from_")
    require(source is not None, "missing input")
    left = source.this
    check_table(left)
    joins = query.args.get("joins") or []
    require(len(joins) <= 1, "multiple joins")
    join = joins[0] if joins else None
    if join:
        check_table(join.this)
        require((join.side, join.kind) in {("", ""), ("", "INNER"), ("LEFT", ""), ("LEFT", "OUTER")},
                "only INNER or LEFT")
        require(all(k in {"this", "on", "side", "kind"} or not v for k, v in join.args.items()),
                "join modifier")
        require(join.this.alias_or_name.casefold() != left.alias_or_name.casefold(), "duplicate aliases")
    scope = build_scope(query)
    schema = {}
    for alias, (_, table) in scope.selected_sources.items():
        check_table(table)
        relation = connection.table(table.name)
        schema[alias] = dict(zip(relation.columns, map(str, relation.types)))
    require(key in schema[left.alias_or_name], "missing key on left input")
    require(schema[left.alias_or_name][key] == "VARCHAR", "probe requires a text business key")

    def column_type(column):
        require(isinstance(column, exp.Column) and not column.db and not column.catalog, "simple column")
        require(column.table or len(schema) == 1, "qualify joined columns")
        binding = schema.get(column.table or left.alias_or_name, {})
        require(column.name in binding, "unresolved column")
        return binding[column.name]

    for column in query.find_all(exp.Column):
        column_type(column)
    if join:
        on = join.args.get("on")
        require(type(on) is exp.EQ, "single equality required")
        require(column_type(on.left) == column_type(on.right), "mixed join types")
        require({on.left.table, on.right.table} == set(schema), "join must connect the inputs")
    where = query.args.get("where")
    if where:
        predicate = where.this
        require(type(predicate) is exp.EQ and isinstance(predicate.expression, exp.Literal)
                and predicate.expression.is_string and column_type(predicate.this) == "VARCHAR",
                "WHERE must compare a text column with a string literal")

    grouping = query.args.get("group")
    require(grouping and grouping.expressions, "explicit GROUP BY required")
    require(all(k == "expressions" or not v for k, v in grouping.args.items()), "group modifier")
    groups = grouping.expressions
    for item in groups:
        check_group(item)
        if isinstance(item, exp.Cast):
            require(column_type(item.this.this) == "DATE", "month requires a DATE input")
        else:
            require(column_type(item) in {"DATE", "VARCHAR"}, "only DATE and text groups")
    projected = [item.unalias() for item in query.selects]
    require(projected[:-1] == groups and isinstance(projected[-1], exp.Sum), "group keys then one SUM")
    measure = projected[-1].this
    require(column_type(measure).startswith("DECIMAL("), "SUM needs an exact decimal column")
    order = query.args.get("order")
    if order:
        require([item.this for item in order.expressions] == groups, "order by all group keys")
        require(not any(item.args.get("with_fill") for item in order.expressions), "order modifier")
    return query, left, join, groups, measure


def generate(connection, sql, key):
    """Build sibling SELECTs. Never add columns or IDs to the supplied baseline."""
    query, left, join, groups, measure = validate(connection, sql, key)
    business_key = exp.column(key, table=left.alias_or_name, quoted=True)
    key_sql = render(business_key)
    source = render(query.args["from_"])
    siblings = {"input": f"SELECT {key_sql} {source}"}
    population = source
    if join:
        on = join.args["on"]
        right_key = next(col for col in (on.left, on.right) if col.table == join.this.alias_or_name)
        # Under ordinary equality only a non-NULL join key can match.
        siblings["right_input"] = f"SELECT {render(right_key)} FROM {render(join.this)}"
        partners = join.copy()
        partners.set("side", "LEFT")
        partners.set("kind", None)
        siblings["partners"] = (
            f"SELECT {key_sql}, {render(right_key)} IS NOT NULL {source} {render(partners)}"
        )
        population += " " + render(join)
    fields = ", ".join(render(item) for item in [business_key, *groups, measure])
    where = query.args.get("where")
    predicate = render(where.this) if where else "TRUE"
    siblings["before_filter"] = f"SELECT {fields}, ({predicate}) {population}"
    siblings["contributions"] = f"SELECT {fields} {population}"
    if where:
        siblings["contributions"] += " " + render(where)
    return siblings, bool(query.args.get("order")), where is not None


def counts(rows):
    frequency = Counter(row[0] for row in rows)
    nulls = frequency.pop(None, 0)
    return {
        "rows": len(rows), "distinct_keys": len(frequency), "null_keys": nulls,
        "repeated": {key: n for key, n in frequency.items() if n > 1},
    }


def totals(rows, position):
    # Preserve an all-NULL bucket and leave missing buckets absent.
    result = {}
    for row in rows:
        bucket = row[position]
        value = row[-1]
        result.setdefault(bucket, None)
        if value is not None:
            result[bucket] = (result[bucket] or Decimal(0)) + value
    return result


def changes(reference, observed):
    result = {}
    for bucket in reference.keys() | observed.keys():
        before = reference.get(bucket, Decimal(0))
        after = observed.get(bucket, Decimal(0))
        delta = None if before is None or after is None else after - before
        result[bucket] = (reference.get(bucket), observed.get(bucket), delta)
    return result


def contributions(rows):
    return [(row[0], row[1:-1], row[-1]) for row in rows]


def overall(rows):
    # A present NULL total has an unknown signed delta. Empty populations contribute zero.
    values = [row[-1] for row in rows if row[-1] is not None]
    return sum(values, Decimal(0)) if values or not rows else None


def summarize(results, baseline, comparator, reference):
    incoming = counts(results["input"].rows)
    before = results["before_filter"].rows
    retained = results["contributions"].rows
    output = counts(retained)
    pre_filter = [row[:-1] for row in before]
    if Counter(row[:-1] for row in before if row[-1] is True) != Counter(retained):
        raise AssertionError("Predicate evaluation differs from WHERE survivors")
    if reference is None:
        reference = contributions(pre_filter)
    observed = contributions(retained)
    by_group = totals(observed, 1)
    if Counter((*group, value) for group, value in by_group.items()) != Counter(baseline.rows):
        raise AssertionError("Sibling contributions differ from the untouched grouped result")
    expected_groups = totals(reference, 1)
    keys_in = {row[0] for row in results["input"].rows} - {None}
    keys_out = {row[0] for row in retained} - {None}
    report = {
        "input": incoming, "output": output, "join": None, "right_input": None, "matches": None,
        "identity": "key buckets only" if incoming["repeated"] or incoming["null_keys"] else "unique input key",
        "missing": sorted(keys_in - keys_out), "where": None, "comparator": comparator,
        "by_key": changes(totals(reference, 0), totals(observed, 0)),
        "by_group": changes(expected_groups, by_group),
        "absent_groups": sorted(expected_groups.keys() - by_group.keys(), key=repr),
        "new_groups": sorted(by_group.keys() - expected_groups.keys(), key=repr),
        "groups_reconciled": True,
    }
    previous, current = overall(reference), overall(observed)
    report["comparator_total"] = previous
    report["observed_total"] = current
    report["net"] = None if previous is None or current is None else current - previous
    if "partners" in results:
        matches = Counter()
        for key, matched in results["partners"].rows:
            matches[key] += int(matched)
        report["matches"] = dict(matches)
        report["join"] = counts(pre_filter)
        right = results["right_input"].rows
        report["right_input"] = {"rows": len(right), "null_join_keys": sum(row[0] is None for row in right)}
    return report


def diagnose(connection, sql, key, comparator, reference=None):
    require(bool(comparator.strip()), "name the comparator")
    siblings, ordered, filtered = generate(connection, sql, key)
    baseline = read_result(connection, sql)
    results = {name: read_result(connection, query) for name, query in siblings.items()}
    after = read_result(connection, sql)
    same_rows = baseline.rows == after.rows if ordered else Counter(baseline.rows) == Counter(after.rows)
    if baseline.columns != after.columns or not same_rows:
        raise AssertionError("Baseline changed during diagnosis")
    with localcontext() as context:
        context.prec = 50
        report = summarize(results, baseline, comparator, reference)
    if filtered:
        truth = Counter(row[-1] for row in results["before_filter"].rows)
        report["where"] = {"true": truth[True], "false": truth[False], "unknown": truth[None]}
    report.update(sql=siblings, checkpoints=results, baseline=baseline, baseline_equal=True, ordered=ordered,
                  comparator_source="supplied contributions" if reference is not None else "before_filter")
    return report
