"""Independent typed baseline and checkpoint expectations for the production adapter."""

from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal
import json

import pytest

from tests.feasibility.native_cases import CASES, snapshot as make_oracle
from tracesql.native import run_native
from tracesql.native_metrics import Comparator, ReferenceContribution
from tracesql.native_report import Amount, Column
from tracesql.native_snapshot import Snapshot, TypedRelation
from tracesql.report import Coverage, Status

D = Decimal
MONTH = date(2026, 11, 1)


def load(name):
    case = CASES[name]
    with make_oracle(case.setup) as oracle:
        names = oracle.execute("SHOW TABLES").fetchall()
        relations = []
        for (table,) in names:
            cursor = oracle.table(table)
            columns = tuple(Column(column, str(kind)) for column, kind in zip(cursor.columns, cursor.types))
            relations.append(TypedRelation(table, columns, tuple(cursor.fetchall())))
    return case, Snapshot(name, "Entire synthetic fixture snapshot", tuple(relations))


def verify(name, rows, counts, where=None):
    case, inputs = load(name)
    comparator = None
    if case.reference is not None:
        comparator = Comparator(case.comparator, "PROJECT_SPEC A07", tuple(
            ReferenceContribution(*row) for row in case.reference
        ))
    report = run_native(case.sql, inputs, case.key, comparator=comparator)
    assert report.status == Status.COMPLETED, report.gaps
    assert report.coverage["execution"] == report.coverage["instrumentation"] == Coverage.COMPLETE
    result = report.native
    assert result.baseline_preserved and result.reconciliation.grouped_baseline_reconciled
    assert result.original_sql == case.sql
    with make_oracle(case.setup) as independent:
        cursor = independent.execute(case.sql)
        assert tuple((col.name, col.logical_type) for col in result.baseline.columns) == tuple(
            (col[0], str(col[1])) for col in cursor.description
        )
        oracle_rows = cursor.fetchall()
        assert Counter(result.baseline.rows) == Counter(oracle_rows) == Counter(rows)
        if result.ordering == "query_order":
            assert result.baseline.rows == tuple(rows) == tuple(oracle_rows)
        for query in result.diagnostic_sql:
            independent.execute(query.sql).fetchall()
        assert Counter(independent.execute(case.sql).fetchall()) == Counter(rows)
    assert tuple(c.population.rows for c in result.checkpoints) == counts
    assert (None if result.where is None else (result.where.true, result.where.false, result.where.unknown)) == where
    return result


def test_sales_simultaneous_key_loss_and_fanout():
    result = verify("sales", [(MONTH, "P001", "North", D("25000.00"))], (3, 3, 3))
    assert result.attribution == "unique_input_key"
    assert [item.population.distinct_non_null_keys for item in result.checkpoints] == [3, 2, 2]
    assert {flow.key: (flow.input_rows, flow.before_filter_rows, flow.output_rows, flow.eliminated_at)
            for flow in result.key_flow} == {
        "T001": (1, 2, 2, None), "T002": (1, 0, 0, "join"), "T003": (1, 1, 1, None),
    }
    assert [(x.partners_per_input_row, x.input_rows) for x in result.join_matches.distribution] == [
        (0, 1), (1, 1), (2, 1),
    ]
    assert [(x.key, x.partner_matches, x.unmatched_input_rows) for x in result.join_matches.by_key] == [
        ("T001", 2, 0), ("T002", 0, 1), ("T003", 1, 0),
    ]
    change = result.reconciliation
    assert change.comparator.kind == "supplied" and change.comparator.source_id == "PROJECT_SPEC A07"
    assert change.comparator_total == Amount("value", D("35000.00"))
    assert change.observed_total == Amount("value", D("25000.00"))
    assert change.net_change == D("-10000.00")
    assert change.known_group_change == change.net_change and change.change_outside_known_groups == 0
    assert {item.key: item.delta for item in change.by_key} == {
        "T001": D("10000.00"), "T002": D("-20000.00"), "T003": D("0.00"),
    }
    assert {item.group: (item.comparator.value, item.observed.state, item.delta) for item in change.by_group} == {
        (MONTH, "P001", "North"): (D("15000.00"), "value", D("10000.00")),
        (MONTH, "P001", "UNMAPPED"): (D("20000.00"), "absent", D("-20000.00")),
    }
    assert {(item.key, item.group): item.delta for item in change.by_key_and_group} == {
        ("T001", (MONTH, "P001", "North")): D("10000"),
        ("T002", (MONTH, "P001", "UNMAPPED")): D("-20000"),
        ("T003", (MONTH, "P001", "North")): D("0"),
    }


@pytest.mark.parametrize(("name", "labels"), [
    ("warehouse", ("zone", "units")), ("renamed", ("sector", "kept")),
])
def test_warehouse_and_renamed_filter(name, labels):
    result = verify(name, [("A", D("10.00"))], (4, 4, 2), (2, 1, 1))
    assert [col.name for col in result.baseline.columns] == list(labels)
    assert result.join_matches is None
    assert {item.key for item in result.key_flow if item.eliminated_at == "where"} == {"S2", "S3"}
    changes = result.reconciliation
    assert changes.comparator.kind == "before_filter" and changes.comparator.source_id == name
    assert changes.comparator_total.value == D("26.00") and changes.net_change == D("-16.00")
    assert {item.key: item.delta for item in changes.by_key} == {
        "S1": D("0"), "S2": D("-5"), "S3": D("-11"), "S4": D("0"),
    }
    assert {item.group: (item.observed.state, item.delta) for item in changes.by_group} == {
        ("A",): ("value", D("-5")), ("B",): ("absent", D("-11")),
    }


def test_changed_fractional_input_and_repeated_business_key_controls():
    changed = verify("changed", [("A", D("10.00")), ("B", D("11.25"))], (4, 4, 3), (3, 1, 0))
    assert changed.reconciliation.net_change == D("-5")
    assert {flow.key for flow in changed.key_flow if flow.eliminated_at} == {"S2"}

    duplicate = verify("duplicate", [("A", D("17.00"))], (5, 5, 3), (3, 1, 1))
    assert duplicate.attribution == "key_buckets_only"
    [repeated] = duplicate.checkpoints[-1].population.repeated_keys
    assert (repeated.key, repeated.rows) == ("S1", 2)
    assert next(change.observed.value for change in duplicate.reconciliation.by_key if change.key == "S1") == D("14")

    null_key = verify("null_key", [("A", D("10.00")), ("C", D("1.25"))], (5, 5, 3), (3, 1, 1))
    assert null_key.attribution == "key_buckets_only"
    assert null_key.checkpoints[0].population.null_key_rows == null_key.checkpoints[-1].population.null_key_rows == 1
    assert next(item.observed.value for item in null_key.reconciliation.by_key if item.key is None) == D("1.25")


def test_left_join_preserves_matched_null_unmatched_and_zero():
    rows = [("A", None), ("B", None), ("C", D("0.00")), ("D", None)]
    result = verify("left", rows, (4, 4, 4))
    changes = {item.group[0]: item.observed for item in result.reconciliation.by_group}
    assert changes == {"A": Amount("null", None), "B": Amount("null", None),
                       "C": Amount("value", D("0.00")), "D": Amount("null", None)}
    assert {item.key: item.partner_matches for item in result.join_matches.by_key} == {
        "K1": 1, "K2": 0, "K3": 1, "K4": 0,
    }
    assert result.join_matches.right_null_join_keys == 1
    filtered = verify("left_filter", [("C", D("0.00"))], (4, 4, 1), (1, 1, 2))
    assert filtered.join_matches == result.join_matches
    assert {flow.key for flow in filtered.key_flow if flow.eliminated_at == "where"} == {"K1", "K2", "K4"}
    assert {item.group[0]: (item.observed.state, item.delta) for item in filtered.reconciliation.by_group} == {
        "A": ("absent", None), "B": ("absent", None), "C": ("value", D("0.00")), "D": ("absent", None),
    }
    assert filtered.reconciliation.net_change == D("0.00")
    assert filtered.reconciliation.unknown_group_changes == 3


def test_inner_join_and_where_attribute_distinct_elimination_stages():
    case, inputs = load("sales")
    sql = case.sql.replace("GROUP BY", "WHERE t.tx_id = 'T001'\nGROUP BY")
    report = run_native(sql, inputs, case.key)
    assert report.status == Status.COMPLETED, report.gaps
    native = report.native
    assert native.baseline.rows == ((MONTH, "P001", "North", D("20000.00")),)
    assert {item.key: item.eliminated_at for item in native.key_flow} == {
        "T001": None, "T002": "join", "T003": "where",
    }
    assert native.reconciliation.comparator.kind == "before_filter"
    assert native.reconciliation.net_change == D("-5000.00")


def test_projection_candidate_preserves_duplicate_rows_and_exposes_key_flow():
    case, inputs = load("duplicate")
    sql = "SELECT s.zone AS place FROM scans s WHERE s.status = 'OK'"
    result = run_native(sql, inputs, case.key)
    assert result.status == Status.COMPLETED, result.gaps
    native = result.native
    assert native.shape == "projection_filter" and native.reconciliation is None
    assert native.baseline.columns == (Column("place", "VARCHAR"),)
    assert native.baseline.rows == (("A",), ("A",), ("A",))
    with make_oracle(case.setup) as connection:
        assert Counter(connection.execute(sql).fetchall()) == Counter(native.baseline.rows)
    assert [(c.population.rows, c.population.distinct_non_null_keys) for c in native.checkpoints] == [
        (5, 4), (5, 4), (3, 2),
    ]
    assert (native.where.true, native.where.false, native.where.unknown) == (3, 1, 1)
    assert {item.key: (item.output_rows, item.eliminated_at) for item in native.key_flow} == {
        "S1": (2, None), "S2": (0, "where"), "S3": (0, "where"), "S4": (1, None),
    }


@pytest.mark.parametrize("sql", [
    "SELECT DISTINCT zone FROM scans", "SELECT * FROM scans",
    "SELECT scan_id, RANK() OVER (ORDER BY units) FROM scans",
    "SELECT zone FROM scans UNION ALL SELECT zone FROM scans",
    "SELECT zone FROM scans WHERE EXISTS (SELECT 1)",
    "SELECT zone, SUM(units) FROM scans GROUP BY zone HAVING SUM(units) > 0",
    "SELECT zone, SUM(units) FROM scans GROUP BY zone ORDER BY units",
    "SELECT zone FROM scans LIMIT 1", "SELECT zone FROM scans; SELECT 1",
    "SELECT zone FROM missing", "SELECT units + 1 FROM scans",
])
def test_unsupported_queries_never_execute_as_native_baselines(sql):
    _, inputs = load("warehouse")
    report = run_native(sql, inputs, "scan_id")
    assert report.status == Status.UNSUPPORTED
    assert report.coverage["execution"] == Coverage.NOT_ASSESSED
    assert report.coverage["instrumentation"] == Coverage.UNSUPPORTED
    assert report.native is None


def test_determinism_and_native_json_value_contract():
    case, inputs = load("sales")
    report = run_native(case.sql, inputs, case.key)
    reordered = replace(inputs, relations=tuple(
        replace(relation, rows=tuple(reversed(relation.rows))) for relation in reversed(inputs.relations)
    ))
    assert report.to_json() == run_native(case.sql, reordered, case.key).to_json()
    data = json.loads(report.to_json())
    assert data["schema_version"] == "1.1" and data["mode"] == "native"
    assert data["native"]["baseline"]["rows"] == [["2026-11-01", "P001", "North", "25000.00"]]
    assert data["execution_engine"]["version"] == "2.0.1"


def test_rejects_input_decimal_without_silent_rounding():
    relation = TypedRelation("items", (Column("key", "VARCHAR"), Column("units", "DECIMAL(4,2)")),
                             (("key1", D("1.002")),))
    report = run_native('SELECT units FROM items', Snapshot("bad-value", "synthetic", (relation,)), "key")
    assert report.status == Status.REJECTED
    assert report.coverage["execution"] == Coverage.NOT_ASSESSED


@pytest.mark.parametrize(("kind", "one", "two"), [
    ("DATE", date(2026, 1, 1), date(2026, 1, 2)),
    ("DECIMAL(7,2)", D("2.50"), D("2.51")),
])
def test_same_type_join_and_occurrence_distribution(kind, one, two):
    # The two occurrences of K share a business key but have different partner counts.
    left = TypedRelation(
        "records", (Column("key", "VARCHAR"), Column("match", kind), Column("place", "VARCHAR"),
                    Column("amount", "DECIMAL(4,2)")),
        (("K", one, "A", D("1.25")), ("K", two, "A", D("0.50")), (None, None, "B", D("0.25"))),
    )
    right = TypedRelation("lookup", (Column("match", kind),), ((one,), (one,), (None,)))
    result = run_native(
        'SELECT r.place, SUM(r.amount) FROM records r LEFT JOIN lookup l ON l."match" = r."match" '
        'GROUP BY r.place ORDER BY r.place DESC',
        Snapshot("same-type", "Whole synthetic inputs", (left, right)), "key",
    )
    assert result.status == Status.COMPLETED, result.gaps
    assert result.native.baseline.rows == (("B", D("0.25")), ("A", D("3.00")))
    assert [(x.partners_per_input_row, x.input_rows) for x in result.native.join_matches.distribution] == [(0, 2), (2, 1)]
    assert result.native.join_matches.right_relation == "lookup"
    assert result.native.attribution == "key_buckets_only"
    assert result.native.checkpoints[-1].population.null_key_rows == 1
    assert next(x.partner_matches for x in result.native.join_matches.by_key if x.key == "K") == 2


def test_exact_wide_decimal_and_finite_extreme_date():
    inputs = TypedRelation(
        "entries", (Column("id", "VARCHAR"), Column("day", "DATE"), Column("units", "DECIMAL(38,2)")),
        (("one", date.max, D("123456789012345678901234567890123456.71")),
         ("two", date.max, D("0.01"))),
    )
    sql = 'SELECT CAST(DATE_TRUNC(\'month\', day) AS DATE), SUM(units) FROM entries GROUP BY CAST(DATE_TRUNC(\'month\', day) AS DATE)'
    report = run_native(sql, Snapshot("exact", "Synthetic exact arithmetic", (inputs,)), "id")
    assert report.status == Status.COMPLETED, report.gaps
    assert report.native.baseline.rows == ((date(9999, 12, 1), D("123456789012345678901234567890123456.72")),)
    assert report.native.reconciliation.observed_total.value == D("123456789012345678901234567890123456.72")


def test_baseline_is_executed_verbatim_twice(monkeypatch):
    import tracesql.native as adapter

    case, inputs = load("warehouse")
    sql = "  /* Preserve original characters */\n" + case.sql
    observed = []
    read = adapter.read_result

    def trace(connection, text):
        observed.append(text)
        return read(connection, text)

    monkeypatch.setattr(adapter, "read_result", trace)
    report = run_native(sql, inputs, case.key)
    assert report.status == Status.COMPLETED, report.gaps
    assert observed[-5:] == [sql, *(query.sql for query in report.native.diagnostic_sql), sql]


def test_failed_reconciliation_with_corrupted_sibling(monkeypatch):
    import tracesql.native as adapter

    case, inputs = load("warehouse")
    read = adapter.read_result
    healthy = run_native(case.sql, inputs, case.key)
    output_sql = next(query.sql for query in healthy.native.diagnostic_sql if query.id == "output")

    def corrupt_output(connection, sql):
        result = read(connection, sql)
        if sql == output_sql:
            return replace(result, rows=result.rows[:-1])
        return result

    monkeypatch.setattr(adapter, "read_result", corrupt_output)
    report = run_native(case.sql, inputs, case.key)
    assert report.status == Status.FAILED
    assert report.coverage["instrumentation"] == Coverage.PARTIAL
    assert report.gaps[0].code == "native_reconciliation_failed"
    assert report.native is None


def test_empty_output_uses_absence_and_declared_partial_population():
    case, inputs = load("warehouse")
    report = run_native(
        case.sql.replace("'OK'", "'MISSING'"),
        replace(inputs, population="Synthetic extract with unknown exclusions", completeness="partial"),
        case.key,
    )
    assert report.status == Status.COMPLETED
    native = report.native
    assert native.snapshot.completeness == "partial"
    assert native.baseline.rows == ()
    assert native.reconciliation.observed_total == Amount("absent", None)
    assert native.reconciliation.net_change == D("-26.00")
    assert set(item.eliminated_at for item in native.key_flow) == {"where"}


def test_static_schema_stays_1_0_and_omits_native_fields():
    from tracesql.static import analyze

    report = json.loads(analyze("SELECT 1").to_json())
    assert report["mode"] == "static" and report["schema_version"] == "1.0"
    assert "native" not in report
