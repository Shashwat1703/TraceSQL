"""Independent golden cases and mutation controls for T010-D."""

from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
import re

import duckdb
import pytest

from tests.feasibility import planner_probe as probe
from tests.feasibility.planner_binding import OUTPUT, SourceKey
from tests.feasibility.planner_cases import (
    BRANCH, BRANCH_OUTPUTS, BRANCH_REF, CHAIN, CHAIN_DATA, CHAIN_OUTPUTS, CHAIN_REF,
    ENTERPRISE, ENTERPRISE_DATA, ENTERPRISE_OUTPUTS, ENTERPRISE_REF, GRAIN, GRAIN_DATA,
    JOIN, JOIN_DATA, JOIN_KEYS, JOIN_REF, MONEY, TEXT, TOTAL, relation,
)
from tracesql.native_metrics import Mismatch
from tracesql.native_snapshot import Snapshot
from tracesql.native_sql import Unsupported


def oracle_db(snapshot):
    """Set up another database using fixture names and direct parameterized inserts."""
    database = duckdb.connect(":memory:")
    for table in snapshot.relations:
        fields = ", ".join(f"{field.name} {field.logical_type}" for field in table.columns)
        database.execute(f"CREATE TABLE {table.name} ({fields})")
        if table.rows:
            placeholders = ", ".join("?" for _ in table.columns)
            database.executemany(f"INSERT INTO {table.name} VALUES ({placeholders})", table.rows)
    return database


def read(database, sql):
    cursor = database.execute(sql)
    return tuple((item[0], str(item[1])) for item in cursor.description), tuple(cursor.fetchall())


def typed_bag(rows):
    return Counter(tuple((type(value), value) for value in row) for row in rows)


def verify_fixture(report, snapshot, original, reference, baseline, oracle):
    """Re-execute every generated statement and check all emitted and internal RHS populations."""
    expected_baseline = oracle[OUTPUT, "output"][0], typed_bag(baseline)
    observed_baseline = tuple((c.name, c.logical_type) for c in report.baseline.columns), typed_bag(report.baseline.rows)
    assert report.plan.original_sql == original and observed_baseline == expected_baseline
    assert set(oracle) == {(check.scope, check.stage) for check in report.checkpoints}
    assert {query.id for query in report.queries} == set(oracle) - {(OUTPUT, "output")}
    with oracle_db(snapshot) as db:
        def assert_query(sql, expected_columns, expected_rows):
            columns, rows = read(db, sql)
            assert columns == expected_columns
            assert typed_bag(rows) == typed_bag(expected_rows)

        assert_query(original, expected_baseline[0], baseline)
        assert_query(reference, expected_baseline[0], baseline)
        for query in report.queries:
            assert_query(query.sql, *oracle[query.id])
        for check in report.checkpoints:
            columns, rows = oracle[check.scope, check.stage]
            assert tuple((col.name, col.logical_type) for col in check.result.columns) == columns
            assert typed_bag(check.result.rows) == typed_bag(rows)
        assert_query(original, expected_baseline[0], baseline)


def field_list(*items):
    return tuple((item, TEXT) if isinstance(item, str) else item for item in items)


def prefixed(alias, fields):
    return tuple((f"{alias}.{name}", kind) for name, kind in fields)


def check_at(report, scope, stage):
    return next(item for item in report.checkpoints if (item.scope, item.stage) == (scope, stage))


def test_chain_scopes_schemas_join_attribution_and_decimal_sum():
    customers, sales = CHAIN_DATA.relations
    active, mapped, total = (CHAIN_OUTPUTS[name] for name in ("active", "mapped", "totals"))
    customer_fields = field_list("customer_id", "territory", "status")
    active_fields = field_list("customer_id", "territory")
    sales_fields = field_list("transaction_id", "customer_id", ("amount", MONEY))
    mapped_fields = field_list("transaction_id", "territory", ("amount", MONEY))
    total_fields = field_list("territory", ("total", TOTAL))
    oracle = {
        ("active", "source"): (prefixed("customers", customer_fields), customers.rows),
        ("active", "where"): (prefixed("customers", customer_fields), (customers.rows[0], customers.rows[1],
                                                                     customers.rows[3], customers.rows[4])),
        ("active", "output"): (active_fields, active),
        ("mapped", "source"): (prefixed("s", sales_fields), sales.rows),
        ("mapped", "right:1"): (prefixed("c", active_fields), active),
        ("mapped", "join:1"): (prefixed("s", sales_fields) + prefixed("c", active_fields),
                              (sales.rows[0] + active[0], sales.rows[0] + active[1], sales.rows[2] + active[2])),
        ("mapped", "output"): (mapped_fields, mapped),
        ("totals", "source"): (prefixed("mapped", mapped_fields), mapped),
        ("totals", "output"): (total_fields, total),
        (OUTPUT, "source"): (prefixed("totals", total_fields), total),
        (OUTPUT, "output"): (total_fields, total),
    }
    report = probe.investigate(CHAIN, CHAIN_DATA, SourceKey("sales", "transaction_id"))
    verify_fixture(report, CHAIN_DATA, CHAIN, CHAIN_REF, total, oracle)
    assert report.coverage == "complete"
    assert {scope.id: scope.dependencies for scope in report.plan.scopes} == {
        "active": (), "mapped": ("active",), "totals": ("mapped",), OUTPUT: ("totals",),
    }
    assert next(q.ctes for q in report.queries if q.id == ("mapped", "join:1")) == ("active",)
    joined = check_at(report, "mapped", "join:1")
    assert dict(joined.key_counts) == {"T1": 2, "T3": 1}
    assert joined.changes == probe.KeyChanges(("T2", "T4", "T5"), ("T1",), ())
    assert check_at(report, "mapped", "output").key_column == "transaction_id"
    assert check_at(report, "totals", "output").attribution == "unavailable"
    assert check_at(report, OUTPUT, "output").attribution == "unavailable"
    assert dict(report.aggregations[0].contribution_by_key_and_group) == {
        ("T1", ("North",)): D("20.00"), ("T3", ("South",)): D("5.00"),
    }


def test_branch_shared_aliases_unrelated_definition_and_duplicate_bags():
    customers = CHAIN_DATA.relations[0].rows
    shared, north, south, paired = (BRANCH_OUTPUTS[name] for name in ("shared", "northern", "southern", "paired"))
    customer = prefixed("customers", field_list("customer_id", "territory", "status"))
    shared_prefix = prefixed("shared", field_list("cid", "label"))
    oracle = {
        ("shared", "source"): (customer, customers),
        ("shared", "where"): (customer, (customers[0], customers[1], customers[3], customers[4])),
        ("shared", "output"): (field_list("cid", "label"), shared),
        ("northern", "source"): (shared_prefix, shared),
        ("northern", "where"): (shared_prefix, (shared[0], shared[1], shared[3])),
        ("northern", "output"): (field_list("cid"), north),
        ("southern", "source"): (shared_prefix, shared),
        ("southern", "where"): (shared_prefix, (shared[2],)),
        ("southern", "output"): (field_list("cid"), south),
        ("paired", "source"): (field_list("n.cid"), north),
        ("paired", "right:1"): (field_list("s.cid"), south),
        ("paired", "join:1"): (field_list("n.cid", "s.cid"), paired),
        ("paired", "output"): (field_list("cid", "other"), paired),
        (OUTPUT, "source"): (field_list("paired.cid", "paired.other"), paired),
        (OUTPUT, "output"): (field_list("cid", "other"), paired),
    }
    report = probe.investigate(BRANCH, CHAIN_DATA, SourceKey("customers", "customer_id"))
    verify_fixture(report, CHAIN_DATA, BRANCH, BRANCH_REF, paired, oracle)
    scopes = {scope.id: scope for scope in report.plan.scopes}
    assert "unused" in scopes and "unused" not in report.plan.active
    assert scopes["paired"].ancestors == ("shared", "northern", "southern")
    assert next(q.ctes for q in report.queries if q.id == ("paired", "join:1")) == (
        "shared", "northern", "southern",
    )
    assert check_at(report, "shared", "output").key_column == "cid"
    assert dict(check_at(report, "paired", "output").key_counts) == {"C1": 2, None: 1}


def test_one_cte_referenced_twice_in_one_scope_multiplies_occurrences():
    sql = """
    WITH c AS (SELECT customer_id FROM customers WHERE status = 'Active')
    SELECT l.customer_id AS left_id, r.customer_id AS right_id
    FROM c l LEFT JOIN c r ON l.customer_id = r.customer_id
    """
    report = probe.investigate(sql, CHAIN_DATA, SourceKey("customers", "customer_id"))
    active_ids = (("C1",), ("C1",), ("C3",), (None,))
    final = (("C1", "C1"),) * 4 + (("C3", "C3"), (None, None))
    ref = """
    SELECT a.customer_id AS left_id, b.customer_id AS right_id
    FROM customers a LEFT JOIN customers b ON a.customer_id = b.customer_id AND b.status = 'Active'
    WHERE a.status = 'Active'
    """
    customers = CHAIN_DATA.relations[0].rows
    schema = prefixed("customers", field_list("customer_id", "territory", "status"))
    oracle = {
        ("c", "source"): (schema, customers),
        ("c", "where"): (schema, (customers[0], customers[1], customers[3], customers[4])),
        ("c", "output"): (field_list("customer_id"), active_ids),
        (OUTPUT, "source"): (field_list("l.customer_id"), active_ids),
        (OUTPUT, "right:1"): (field_list("r.customer_id"), active_ids),
        (OUTPUT, "join:1"): (field_list("l.customer_id", "r.customer_id"), final),
        (OUTPUT, "output"): (field_list("left_id", "right_id"), final),
    }
    verify_fixture(report, CHAIN_DATA, sql, ref, final, oracle)
    assert next(q.ctes for q in report.queries if q.id == (OUTPUT, "join:1")) == ("c",)
    assert dict(check_at(report, OUTPUT, "output").key_counts) == {"C1": 4, "C3": 1, None: 1}


def test_sequential_left_inner_where_and_aggregation_with_hidden_loss():
    deliveries, tags, permits = (table.rows for table in JOIN_DATA.relations)
    a, b, c, d, missing_key, e, f, _ = deliveries
    yes, no, t2, t3, _ = tags
    first = (a + yes, a + no, b + t2, c + t3, d + (None, None),
             missing_key + yes, missing_key + no, e + (None, None), f + t3, f + t3)
    second = tuple(first[i] + ("z1",) for i in (0, 1, 3, 4, 5, 6, 8, 9))
    retained = tuple(second[i] for i in (0, 2, 4, 6, 7))
    left = field_list("d.delivery", "d.tag", "d.zone", ("d.amount", MONEY))
    tag_fields = field_list("t.tag", "t.flag")
    permit_fields = field_list("p.zone")
    output = (("z1", D("19.00")),)
    oracle = {
        (OUTPUT, "source"): (left, deliveries),
        (OUTPUT, "right:1"): (tag_fields, tags),
        (OUTPUT, "join:1"): (left + tag_fields, first),
        (OUTPUT, "right:2"): (permit_fields, permits),
        (OUTPUT, "join:2"): (left + tag_fields + permit_fields, second),
        (OUTPUT, "where"): (left + tag_fields + permit_fields, retained),
        (OUTPUT, "output"): (field_list("zone", ("total", TOTAL)), output),
    }
    report = probe.investigate(JOIN, JOIN_DATA, SourceKey("deliveries", "delivery"))
    verify_fixture(report, JOIN_DATA, JOIN, JOIN_REF, output, oracle)
    stages = [check_at(report, OUTPUT, stage) for stage in ("source", "join:1", "join:2", "where")]
    assert [dict(stage.key_counts) for stage in stages] == list(JOIN_KEYS)
    assert [stage.population.distinct_non_null_keys for stage in stages] == [6, 6, 4, 3]
    assert [stage.population.null_key_rows for stage in stages] == [1, 2, 2, 1]
    assert stages[1].changes == probe.KeyChanges((), ("A",), ("F",))
    assert stages[2].changes == probe.KeyChanges(("B", "E"), (), ("A", "F"))
    assert stages[3].changes == probe.KeyChanges(("D",), (), ("A", "F"))
    assert report.matches[OUTPUT, 1] == probe.MatchCounts(((0, 2), (1, 4), (2, 2)), (
        ("A", 2, 0), ("B", 1, 0), ("C", 1, 0), ("D", 0, 1), ("E", 0, 1), ("F", 2, 0), (None, 2, 0),
    ), 1, 1)
    assert report.matches[OUTPUT, 2] == probe.MatchCounts(((0, 2), (1, 8)), (
        ("A", 2, 0), ("B", 0, 1), ("C", 1, 0), ("D", 1, 0), ("E", 0, 1), ("F", 2, 0), (None, 2, 0),
    ), 1, 1)
    assert report.predicates[OUTPUT] == probe.PredicateOutcomes(5, 2, 1)
    assert dict(report.aggregations[0].contribution_by_key_and_group) == {
        ("A", ("z1",)): D("10.00"), ("C", ("z1",)): D("5.00"), ("F", ("z1",)): D("2.00"),
        (None, ("z1",)): D("2.00"),
    }
    assert check_at(report, OUTPUT, "output").attribution == "unavailable"


def test_inner_join_lookalike_has_flat_row_count_with_simultaneous_loss_and_duplication():
    sql = JOIN.replace("LEFT JOIN tags", "INNER JOIN tags")
    deliveries, tags, permits = (table.rows for table in JOIN_DATA.relations)
    a, b, c, _, missing_key, _, f, _ = deliveries
    yes, no, t2, t3, _ = tags
    first = (a + yes, a + no, b + t2, c + t3, missing_key + yes, missing_key + no, f + t3, f + t3)
    second = tuple(first[i] + ("z1",) for i in (0, 1, 3, 4, 5, 6, 7))
    retained = tuple(second[i] for i in (0, 2, 3, 5, 6))
    left = field_list("d.delivery", "d.tag", "d.zone", ("d.amount", MONEY))
    tag_fields = field_list("t.tag", "t.flag")
    permit_fields = field_list("p.zone")
    result = (("z1", D("19.00")),)
    report = probe.investigate(sql, JOIN_DATA, SourceKey("deliveries", "delivery"))
    verify_fixture(report, JOIN_DATA, sql, JOIN_REF, result, {
        (OUTPUT, "source"): (left, deliveries),
        (OUTPUT, "right:1"): (tag_fields, tags),
        (OUTPUT, "join:1"): (left + tag_fields, first),
        (OUTPUT, "right:2"): (permit_fields, permits),
        (OUTPUT, "join:2"): (left + tag_fields + permit_fields, second),
        (OUTPUT, "where"): (left + tag_fields + permit_fields, retained),
        (OUTPUT, "output"): (field_list("zone", ("total", TOTAL)), result),
    })
    initial = check_at(report, OUTPUT, "source")
    joined = check_at(report, OUTPUT, "join:1")
    assert len(initial.result.rows) == len(joined.result.rows) == 8
    assert joined.changes == probe.KeyChanges(("D", "E"), ("A",), ("F",))
    assert joined.population.distinct_non_null_keys == 4 and joined.population.null_key_rows == 2
    assert report.predicates[OUTPUT] == probe.PredicateOutcomes(5, 2, 0)


@pytest.mark.parametrize(
    ("dimensions", "kept", "rows", "extras", "total", "outcome"),
    [
        ((*GRAIN, "channel"), None, (
            ("Q1", "E1", "P1", "Web", D("4.00")), ("Q1", "E1", "P1", "Desk", D("6.00")),
            ("Q1", "E1", "P2", "Desk", D("5.00")), ("Q1", "E2", None, "Desk", D("7.00")),
            ("Q1", "E2", None, "Web", D("3.00")),
        ), ("channel",), D("25.00"), "violated"),
        (GRAIN, (1, 2, 3), (
            ("Q1", "E1", "P1", D("6.00")), ("Q1", "E1", "P2", D("5.00")), ("Q1", "E2", None, D("7.00")),
        ), (), D("18.00"), "satisfied"),
        ((*GRAIN, "cohort"), None, (
            ("Q1", "E1", "P1", "Main", D("10.00")), ("Q1", "E1", "P2", "Main", D("5.00")),
            ("Q1", "E2", None, "Other", D("10.00")),
        ), ("cohort",), D("25.00"), "satisfied"),
        (GRAIN[:2], None, (
            ("Q1", "E1", D("15.00")), ("Q1", "E2", D("10.00")),
        ), (), D("25.00"), "missing_columns"),
    ],
    ids=("right-total-wrong-grain", "right-grain-wrong-total", "dependent-extra-group", "missing-dimension"),
)
def test_grain_is_independent_of_totals(dimensions, kept, rows, extras, total, outcome):
    names = ", ".join(dimensions)
    where = " WHERE channel = 'Desk'" if kept else ""
    sql = f"SELECT {names}, SUM(amount) AS total FROM ledger{where} GROUP BY {names}"
    grain = probe.Grain(GRAIN, null_policy="equal")
    report = probe.investigate(sql, GRAIN_DATA, grain=grain)
    assert report.grain.outcome == outcome
    assert report.grain.additional_group_dimensions == extras
    missing = ("product_id",) if outcome == "missing_columns" else ()
    assert report.grain.missing_group_dimensions == report.grain.missing_columns == missing
    assert report.grain.absent_from_output is report.grain.absent_from_reference is None
    assert sum(row[-1] for row in report.baseline.rows) == total
    # The supplied fixture measure expectation is 25.00 independently of the declared grain.
    assert (total == D("25.00")) == (kept is None)
    assert report.aggregations[0].contribution_by_key_and_group is None
    if outcome == "violated":
        assert report.grain.duplicates == ((("Q1", "E1", "P1"), 2), (("Q1", "E2", None), 2))
        assert report.grain.null_combinations == ((("Q1", "E2", None), 2),)
    else:
        assert report.grain.duplicates == ()
    # Standalone VALUES reference built from the hand-labelled output, with explicit DuckDB types.
    fields = field_list(*dimensions, ("total", TOTAL))

    def literal(value, kind):
        token = "NULL" if value is None else f"'{value}'"
        return f"CAST({token} AS {kind})"

    tuples = ", ".join("(" + ", ".join(literal(value, kind) for value, (_, kind) in zip(row, fields)) + ")"
                       for row in rows)
    ref = f"SELECT * FROM (VALUES {tuples}) AS expected({names}, total)"
    [table] = GRAIN_DATA.relations
    source_schema = field_list("ledger.quarter", "ledger.entity_id", "ledger.product_id", "ledger.channel",
                               "ledger.cohort", ("ledger.amount", MONEY))
    oracle = {(OUTPUT, "source"): (source_schema, table.rows), (OUTPUT, "output"): (fields, rows)}
    if kept:
        oracle[OUTPUT, "where"] = source_schema, tuple(table.rows[i] for i in kept)
    verify_fixture(report, GRAIN_DATA, sql, ref, rows, oracle)


def test_grain_null_policy_and_completeness_require_explicit_declarations():
    sql = """
    SELECT quarter, entity_id, product_id, SUM(amount) AS total FROM ledger
    GROUP BY quarter, entity_id, product_id
    """
    default = probe.investigate(sql, GRAIN_DATA, grain=probe.Grain(GRAIN)).grain
    equal = probe.investigate(sql, GRAIN_DATA, grain=probe.Grain(GRAIN, "equal")).grain
    assert default.outcome == "violated" and equal.outcome == "satisfied"
    assert default.null_policy == "reject" and equal.null_policy == "equal"
    assert equal.duplicates == () and equal.null_combinations == ((("Q1", "E2", None), 1),)
    assert equal.absent_from_output is equal.absent_from_reference is None
    reference = (("Q1", "E1", "P1"), ("Q1", "E1", "P9"), ("Q1", "E2", None))
    supplied = probe.investigate(sql, GRAIN_DATA, grain=probe.Grain(GRAIN, "equal", reference)).grain
    assert supplied.outcome == "reference_mismatch"
    assert supplied.absent_from_output == (("Q1", "E1", "P9"),)
    assert supplied.absent_from_reference == (("Q1", "E1", "P2"),)
    named_measure = probe.investigate(sql, GRAIN_DATA, grain=probe.Grain(("quarter", "total"))).grain
    assert named_measure.missing_columns == () and named_measure.missing_group_dimensions == ("total",)


def enterprise_oracle():
    posted, catalog, mapped, eligible, permitted, filtered, output = (
        ENTERPRISE_OUTPUTS[name] for name in ("posted", "catalog", "mapped", "eligible", "permitted", "filtered", "output")
    )
    ledger, product_map, approvals = (table.rows for table in ENTERPRISE_DATA.relations)
    sale_fields = field_list("id", "quarter", "entity", "product", ("amount", MONEY))
    sale_with_flag = (*sale_fields, ("flag", TEXT))
    map_fields = field_list("sku", "flag")
    ledger_prefix = prefixed("ledger", (*sale_fields, ("state", TEXT)))
    eligible_fields = field_list("entity")
    return {
        ("posted", "source"): (ledger_prefix, ledger),
        ("posted", "where"): (ledger_prefix, tuple(ledger[i] for i in (0, 1, 2, 3, 5, 6))),
        ("posted", "output"): (sale_fields, posted),
        ("catalog", "source"): (prefixed("product_map", map_fields), product_map),
        ("catalog", "output"): (map_fields, catalog),
        ("mapped", "source"): (prefixed("s", sale_fields), posted),
        ("mapped", "right:1"): (prefixed("c", map_fields), catalog),
        ("mapped", "join:1"): (prefixed("s", sale_fields) + prefixed("c", map_fields),
                               tuple(row[:-1] + (sku, row[-1]) for row, sku in
                                     zip(mapped, ("P1", "P1", "P2", "P3", None, "P5", None), strict=True))),
        ("mapped", "output"): (sale_with_flag, mapped),
        ("eligible", "source"): (field_list("approvals.entity", "approvals.decision"), approvals),
        ("eligible", "where"): (field_list("approvals.entity", "approvals.decision"), (("E1", "yes"),)),
        ("eligible", "output"): (eligible_fields, eligible),
        ("permitted", "source"): (prefixed("m", sale_with_flag), mapped),
        ("permitted", "right:1"): (field_list("e.entity"), eligible),
        ("permitted", "join:1"): (prefixed("m", sale_with_flag) + field_list("e.entity"),
                                  tuple(row + ("E1",) for row in permitted)),
        ("permitted", "output"): (sale_with_flag, permitted),
        ("filtered", "source"): (prefixed("permitted", sale_with_flag), permitted),
        ("filtered", "where"): (prefixed("permitted", sale_with_flag), (permitted[0], permitted[2], permitted[4])),
        ("filtered", "output"): (sale_fields, filtered),
        (OUTPUT, "source"): (prefixed("filtered", sale_fields), filtered),
        (OUTPUT, "output"): (field_list("quarter", "entity", "product", ("total", TOTAL)), output),
    }


@pytest.mark.parametrize("names", [
    {},
    {"ledger": "events", "product_map": "labels", "approvals": "authorizations", "posted": "accepted_events",
     "catalog": "codes", "mapped": "labelled", "eligible": "allowed", "permitted": "authorized",
     "filtered": "retained", "id": "event_id", "quarter": "qtr", "entity": "account", "product": "item",
     "amount": "value_exact", "flag": "label_flag", "sku": "item_code"},
], ids=("original-names", "renamed-sources-fields-and-scopes"))
def test_enterprise_with_independent_reference_and_full_checkpoint_oracle(names):
    def name(identifier):
        return names.get(identifier, identifier)

    def translate(sql):
        return re.sub(r"'[^']*'|[A-Za-z_]\w*", lambda match: name(match.group()), sql)

    snapshot = replace(ENTERPRISE_DATA, relations=tuple(
        replace(rel, name=name(rel.name), columns=tuple(replace(col, name=name(col.name)) for col in rel.columns))
        for rel in ENTERPRISE_DATA.relations
    ))
    original = translate(ENTERPRISE)
    declared = probe.Grain(tuple(name(col) for col in ("quarter", "entity", "product")))
    oracle = {
        (name(scope), stage): (
            tuple((".".join(name(part) for part in col.split(".")), kind) for col, kind in fields), rows,
        )
        for (scope, stage), (fields, rows) in enterprise_oracle().items()
    }
    report = probe.investigate(original, snapshot, SourceKey(name("ledger"), name("id")), declared)
    verify_fixture(report, snapshot, original, translate(ENTERPRISE_REF), ENTERPRISE_OUTPUTS["output"], oracle)
    assert report.coverage == "complete" and report.grain.outcome == "satisfied"
    assert report.grain.additional_group_dimensions == report.grain.missing_group_dimensions == ()
    assert check_at(report, name("mapped"), "join:1").changes.newly_repeated == ("L1",)
    assert check_at(report, name("mapped"), "join:1").key_column == "s." + name("id")
    assert check_at(report, name("permitted"), "join:1").changes.eliminated == ("L2",)
    filtered = check_at(report, name("filtered"), "where")
    assert filtered.changes.eliminated == ("L4", "L7")
    assert filtered.changes.previously_repeated == ("L1",)
    assert dict(filtered.key_counts) == {"L1": 1, "L3": 1, "L6": 1}
    assert report.predicates[name("filtered")] == probe.PredicateOutcomes(3, 1, 2)
    assert dict(report.aggregations[-1].contribution_by_key_and_group) == {
        ("L1", ("Q1", "E1", "P1")): D("10.00"), ("L3", ("Q1", "E1", "P3")): D("5.00"),
        ("L6", ("Q1", "E1", "P5")): None,
    }


def test_partial_carries_distinct_dependency_gaps_and_keeps_both_verified_branches():
    sql = """
    WITH prepared AS (SELECT customer_id, territory FROM customers WHERE status = 'Active'),
         dedup AS (SELECT DISTINCT territory FROM prepared),
         carried AS (SELECT territory FROM dedup),
         independent AS (SELECT territory AS label FROM customers WHERE status = 'Inactive')
    SELECT c.territory FROM carried c INNER JOIN independent i ON c.territory = i.label
    """
    ref = """
    SELECT k.territory FROM customers k WHERE k.status = 'Inactive'
      AND EXISTS (SELECT 1 FROM customers c WHERE c.status = 'Active' AND c.territory = k.territory)
    """
    report = probe.investigate(sql, CHAIN_DATA, SourceKey("customers", "customer_id"))
    scopes = {scope.id: scope for scope in report.plan.scopes}
    assert report.coverage == "partial"
    assert scopes["dedup"].gaps == ("unsupported_distinct",)
    assert scopes["carried"].gaps == ("unsupported_dependency:dedup",)
    assert scopes[OUTPUT].gaps == ("unsupported_dependency:carried",)
    assert not report.aggregations and not report.matches
    assert check_at(report, "independent", "output").attribution == "unavailable"
    customers = CHAIN_DATA.relations[0].rows
    schema = field_list("customers.customer_id", "customers.territory", "customers.status")
    expected = {
        ("prepared", "source"): (schema, customers),
        ("prepared", "where"): (schema, (customers[0], customers[1], customers[3], customers[4])),
        ("prepared", "output"): (field_list("customer_id", "territory"), CHAIN_OUTPUTS["active"]),
        ("independent", "source"): (schema, customers),
        ("independent", "where"): (schema, (customers[2],)),
        ("independent", "output"): (field_list("label"), (("South",),)),
    }
    assert {(check.scope, check.stage) for check in report.checkpoints} == set(expected)
    assert {query.id for query in report.queries} == set(expected)
    with oracle_db(CHAIN_DATA) as db:
        baseline = field_list("territory"), (("South",),)
        assert read(db, sql) == read(db, ref) == baseline
        for query in report.queries:
            columns, rows = read(db, query.sql)
            assert columns == expected[query.id][0] and typed_bag(rows) == typed_bag(expected[query.id][1])
        assert read(db, sql) == baseline and report.baseline.rows == baseline[1]


def test_dropped_key_never_rebinds_to_unrelated_output_with_same_name():
    sql = """
    WITH lost AS (SELECT territory FROM customers WHERE status = 'Active')
    SELECT territory AS customer_id FROM lost
    """
    report = probe.investigate(sql, CHAIN_DATA, SourceKey("customers", "customer_id"))
    assert report.coverage == "complete"
    assert dict(check_at(report, "lost", "where").key_counts) == {"C1": 2, "C3": 1, None: 1}
    assert check_at(report, "lost", "output").key_counts is None
    assert check_at(report, OUTPUT, "output").attribution == "unavailable"
    assert Counter(report.baseline.rows) == {("North",): 3, ("South",): 1}


def test_plain_column_label_uses_bound_spelling_and_cte_case_mismatch_fails_closed():
    sql = "SELECT CUSTOMER_ID FROM CUSTOMERS"
    report = probe.investigate(sql, CHAIN_DATA)
    customers = CHAIN_DATA.relations[0].rows
    expected = (("C1",), ("C1",), ("C2",), ("C3",), (None,))
    verify_fixture(report, CHAIN_DATA, sql, "SELECT customer_id FROM customers", expected, {
        (OUTPUT, "source"): (field_list("CUSTOMERS.customer_id", "CUSTOMERS.territory", "CUSTOMERS.status"),
                             customers),
        (OUTPUT, "output"): (field_list("customer_id"), expected),
    })
    alternate_case = "WITH Alpha AS (SELECT customer_id FROM customers) SELECT customer_id FROM alpha"
    with oracle_db(CHAIN_DATA) as db:
        assert typed_bag(read(db, alternate_case)[1]) == typed_bag(expected)
    with pytest.raises(Unsupported, match="matching spelling"):
        probe.investigate(alternate_case, CHAIN_DATA)


def test_date_and_decimal_equijoins_and_exact_sum_beyond_default_decimal_precision():
    money = "DECIMAL(38,2)"
    day = date(2026, 4, 1)
    large = D("99999999999999999999999999999999999.10")
    small = D("0.01")
    a = (("A", day, D("1.20"), large), ("B", day, D("1.20"), small), ("C", None, D("1.20"), small))
    r = ((day,), (None,))
    s = ((D("1.20"),), (None,))
    data = Snapshot("typed", "Synthetic exact date and decimal equality", (
        relation("events", (("id", TEXT), ("day", "DATE"), ("code", MONEY), ("value", money)), a),
        relation("days", (("day", "DATE"),), r),
        relation("codes", (("code", MONEY),), s),
    ))
    sql = """
    SELECT a.day, SUM(a.value) AS total FROM events a
    INNER JOIN days r ON a.day = r.day LEFT JOIN codes s ON s.code = a.code GROUP BY a.day
    """
    ref = """
    SELECT day, SUM(value) AS total FROM events
    WHERE EXISTS (SELECT 1 FROM days WHERE days.day = events.day) GROUP BY day
    """
    left = field_list("a.id", ("a.day", "DATE"), ("a.code", MONEY), ("a.value", money))
    right_day, right_code = (("r.day", "DATE"),), (("s.code", MONEY),)
    result = ((day, D("99999999999999999999999999999999999.11")),)
    report = probe.investigate(sql, data, SourceKey("events", "id"))
    verify_fixture(report, data, sql, ref, result, {
        (OUTPUT, "source"): (left, a),
        (OUTPUT, "right:1"): (right_day, r),
        (OUTPUT, "join:1"): (left + right_day, (a[0] + r[0], a[1] + r[0])),
        (OUTPUT, "right:2"): (right_code, s),
        (OUTPUT, "join:2"): (left + right_day + right_code, (a[0] + r[0] + s[0], a[1] + r[0] + s[0])),
        (OUTPUT, "output"): (field_list(("day", "DATE"), ("total", money)), result),
    })
    assert check_at(report, OUTPUT, "join:1").changes.eliminated == ("C",)
    assert report.matches[OUTPUT, 1].left_null_join_rows == report.matches[OUTPUT, 1].right_null_join_rows == 1


@pytest.mark.parametrize(("broken", "error"), [
    ("WITH RECURSIVE c AS (SELECT customer_id FROM customers) SELECT customer_id FROM c", "Recursive"),
    ("""WITH c AS (WITH c AS (SELECT customer_id FROM customers) SELECT customer_id FROM c)
        SELECT customer_id FROM c""", "Nested"),
    ("WITH customers AS (SELECT transaction_id FROM sales) SELECT transaction_id FROM customers", "shadowing"),
    ("SELECT c.customer_id FROM (SELECT customer_id FROM customers) c", "Nested"),
    ("""SELECT c.customer_id FROM customers c WHERE EXISTS
        (SELECT s.customer_id FROM sales s WHERE s.customer_id = c.customer_id)""", "correlated"),
    ("SELECT random() AS coin FROM customers", "explicit column"),
    ("SELECT current_date AS as_of FROM customers", "explicit column"),
    ("WITH unused AS (SELECT random() AS coin FROM sales) SELECT customer_id FROM customers", "explicit column"),
    ("SELECT customer_id FROM customers WHERE random() = 'Y'", "explicit column"),
    ("SELECT DISTINCT ON (customer_id) customer_id FROM customers", "simple DISTINCT"),
    ("SELECT * FROM customers", "explicit column"),
    ("SELECT customer_id FROM customers ORDER BY customer_id", "SELECT modifier"),
    ("SELECT customer_id FROM customers WHERE status = 'Active' OR status = 'Inactive'", "WHERE supports"),
    ("SELECT c.customer_id FROM customers c JOIN sales C ON c.customer_id = C.customer_id", "aliases"),
    ("SELECT customer_id FROM customers JOIN sales ON customers.customer_id = sales.customer_id", "Qualify"),
    ("SELECT c.customer_id AS id, c.territory AS ID FROM customers c", "aliases"),
    ("SELECT c.customer_id FROM customers c LEFT JOIN sales s USING (customer_id)", "JOIN"),
    ("SELECT c.customer_id FROM customers c RIGHT JOIN sales s ON c.customer_id = s.customer_id", "INNER or LEFT"),
    ("SELECT c.customer_id FROM customers c JOIN sales s ON c.customer_id IS NOT DISTINCT FROM s.customer_id",
     "ordinary equality"),
    ("SELECT c.customer_id FROM customers c JOIN sales s ON c.customer_id = s.amount", "identical logical"),
    ("SELECT customer_id FROM unknown_relation", "registered source"),
    ("SELECT customer_id FROM customers UNION ALL SELECT customer_id FROM sales", "native SELECT"),
])
def test_unsupported_shapes_fail_before_snapshot_execution(broken, error, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("An unsupported shape reached DuckDB")

    monkeypatch.setattr(probe.duckdb, "connect", fail)
    with pytest.raises(Unsupported, match=error):
        probe.investigate(broken, CHAIN_DATA)


def test_naive_distinct_and_grouping_column_injections_change_actual_output():
    sql = "SELECT DISTINCT territory FROM customers"
    result = probe.investigate(sql, CHAIN_DATA, SourceKey("customers", "customer_id"))
    assert result.coverage == "unsupported" and result.checkpoints == result.queries == ()
    with oracle_db(CHAIN_DATA) as db:
        columns, untouched = read(db, sql)
        assert columns == field_list("territory") and Counter(untouched) == {("North",): 1, ("South",): 1}
        assert typed_bag(result.baseline.rows) == typed_bag(untouched)
        _, injected = read(db, "SELECT DISTINCT territory, customer_id FROM customers")
        assert Counter(row[:1] for row in injected) == {("North",): 2, ("South",): 2}
    with oracle_db(GRAIN_DATA) as db:
        untouched = "SELECT entity_id, SUM(amount) AS total FROM ledger GROUP BY entity_id"
        assert Counter(read(db, untouched)[1]) == {("E1", D("15.00")): 1, ("E2", D("10.00")): 1}
        with pytest.raises(duckdb.BinderException):
            db.execute("SELECT entity_id, SUM(amount), channel FROM ledger GROUP BY entity_id")
        regrouped = "SELECT entity_id, channel, SUM(amount) AS total FROM ledger GROUP BY entity_id, channel"
        rows = read(db, regrouped)[1]
        assert len(rows) == 4 and sum(row[-1] for row in rows) == D("25.00")


@pytest.mark.parametrize(("candidate", "id", "transform", "message"), [
    (JOIN, (OUTPUT, "join:1"), lambda sql: sql.replace("LEFT JOIN", "INNER JOIN"), "row bag differs"),
    (JOIN, (OUTPUT, "join:2"), lambda sql: f"SELECT DISTINCT * FROM ({sql})", "row bag differs"),
    (JOIN, (OUTPUT, "join:1"),
     lambda sql: f"""SELECT * REPLACE ('bad' AS "t.flag") FROM ({sql})""", "row bag differs"),
    (JOIN, (OUTPUT, "where"),
     lambda sql: f"""SELECT * REPLACE (CAST("d.amount" AS DOUBLE) AS "d.amount") FROM ({sql})""", "schema differs"),
    (CHAIN, ("totals", "output"),
     lambda sql: f"""SELECT * REPLACE (CAST("total" + 1 AS DECIMAL(38,2)) AS "total") FROM ({sql})""",
     "row bag differs"),
])
def test_mutated_generated_siblings_are_detected(candidate, id, transform, message, monkeypatch):
    original_generator = probe.generate

    def mutate(plan):
        queries = original_generator(plan)
        assert any(q.id == id and transform(q.sql) != q.sql for q in queries)
        return tuple(replace(q, sql=transform(q.sql)) if q.id == id else q for q in queries)

    monkeypatch.setattr(probe, "generate", mutate)
    snapshot = JOIN_DATA if candidate == JOIN else CHAIN_DATA
    with pytest.raises(Mismatch, match=message):
        probe.investigate(candidate, snapshot)


def test_query_budget_stops_dense_graph_before_duckdb(monkeypatch):
    definitions = []
    for i in range(8):
        first = f"layer{i - 1}" if i else "sales"
        definitions.append(f"""layer{i} AS (
            SELECT a.customer_id FROM {first} a
            JOIN sales b ON a.customer_id = b.customer_id
            JOIN sales c ON a.customer_id = c.customer_id
            JOIN sales d ON a.customer_id = d.customer_id
        )""")
    sql = "WITH " + ", ".join(definitions) + " SELECT customer_id FROM layer7"

    def fail(*args, **kwargs):
        pytest.fail("An over-budget graph reached DuckDB")

    monkeypatch.setattr(probe.duckdb, "connect", fail)
    with pytest.raises(Unsupported, match="query count"):
        probe.investigate(sql, CHAIN_DATA)


def test_row_fetch_limit_catches_amplification_with_small_inputs():
    data = Snapshot("budget", "Synthetic high-fanout control", (
        relation("events", (("id", TEXT), ("code", TEXT), ("amount", MONEY)),
                 tuple((str(i), "x", D("1.00")) for i in range(45))),
        relation("matches", (("code", TEXT),), (("x",),) * 45),
    ))
    sql = """
    SELECT e.code, SUM(e.amount) AS total FROM events e
    INNER JOIN matches m ON m.code = e.code GROUP BY e.code
    """
    with oracle_db(data) as db:
        assert read(db, sql)[1] == (("x", D("2025.00")),)
    with pytest.raises(Unsupported, match="fetched-row limit"):
        probe.investigate(sql, data, SourceKey("events", "id"))
