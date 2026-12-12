"""Independent arithmetic and row-bag checks for the T009-B native probe."""

from collections import Counter
from decimal import Decimal

import duckdb
import pytest

from native_cases import CASES, MONTH, SCANS, snapshot
from native_probe import Unsupported, diagnose, generate, read_result


def amount(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def run(name):
    case = CASES[name]
    with snapshot(case.setup) as connection:
        result = diagnose(connection, case.sql, case.key, case.comparator, case.reference)
        assert result["baseline_equal"] and result["groups_reconciled"]
        return result


def test_sales_policy_and_untouched_result():
    report = run("sales")
    assert report["comparator"] == "A07 fixture policy"
    assert report["baseline"].columns == (
        ("sales_month", "DATE"), ("product", "VARCHAR"), ("territory", "VARCHAR"),
        ("total", "DECIMAL(38,2)"),
    )
    assert report["baseline"].rows == [(MONTH, "P001", "North", amount(25000))]
    assert report["input"] == {
        "rows": 3, "distinct_keys": 3, "null_keys": 0, "repeated": {},
    }
    assert report["right_input"] == {"rows": 3, "null_join_keys": 0}
    assert report["join"] == report["output"] == {
        "rows": 3, "distinct_keys": 2, "null_keys": 0, "repeated": {"T001": 2},
    }
    assert report["matches"] == {"T001": 2, "T002": 0, "T003": 1}
    assert report["missing"] == ["T002"]
    assert report["where"] is None
    assert report["by_key"] == {
        "T001": (amount(10000), amount(20000), amount(10000)),
        "T002": (amount(20000), None, amount(-20000)),
        "T003": (amount(5000), amount(5000), amount(0)),
    }
    assert report["by_group"] == {
        (MONTH, "P001", "North"): (amount(15000), amount(25000), amount(10000)),
        (MONTH, "P001", "UNMAPPED"): (amount(20000), None, amount(-20000)),
    }
    assert report["absent_groups"] == [(MONTH, "P001", "UNMAPPED")]
    assert report["comparator_total"] == amount(35000)
    assert report["observed_total"] == amount(25000)
    assert Counter(report["checkpoints"]["contributions"].rows) == Counter([
        ("T001", MONTH, "P001", "North", amount(10000)),
        ("T001", MONTH, "P001", "North", amount(10000)),
        ("T003", MONTH, "P001", "North", amount(5000)),
    ])
    assert report["net"] == amount(-10000)


def test_additional_mapping_changes_contributions():
    report = run("extra_mapping")
    assert report["matches"] == {"T001": 2, "T002": 0, "T003": 2}
    assert report["right_input"]["rows"] == report["join"]["rows"] == 4
    assert report["output"]["repeated"] == {"T001": 2, "T003": 2}
    assert report["by_key"]["T003"] == (amount(5000), amount(10000), amount(5000))
    assert report["by_group"][(MONTH, "P001", "North")] == (amount(15000), amount(30000), amount(15000))
    assert report["absent_groups"] == [(MONTH, "P001", "UNMAPPED")]
    assert report["net"] == amount(-5000)


@pytest.mark.parametrize(("name", "labels"), [
    ("warehouse", ("zone", "units")), ("renamed", ("sector", "kept")),
])
def test_filter_without_join(name, labels):
    report = run(name)
    assert report["comparator"] == "pre-filter population"
    assert report["baseline"].columns == ((labels[0], "VARCHAR"), (labels[1], "DECIMAL(38,2)"))
    assert report["baseline"].rows == [("A", amount(10))]
    assert report["input"] == {"rows": 4, "distinct_keys": 4, "null_keys": 0, "repeated": {}}
    assert report["join"] is None and report["matches"] is None
    assert report["where"] == {"true": 2, "false": 1, "unknown": 1}
    assert Counter(report["checkpoints"]["before_filter"].rows) == Counter([
        ("S1", "A", amount(7), True), ("S2", "A", amount(5), False),
        ("S3", "B", amount(11), None), ("S4", "A", amount(3), True),
    ])
    assert report["comparator_total"] == amount(26)
    assert report["observed_total"] == amount(10)
    assert report["output"] == {"rows": 2, "distinct_keys": 2, "null_keys": 0, "repeated": {}}
    assert report["missing"] == ["S2", "S3"]
    assert report["by_key"] == {
        "S1": (amount(7), amount(7), amount(0)),
        "S2": (amount(5), None, amount(-5)),
        "S3": (amount(11), None, amount(-11)),
        "S4": (amount(3), amount(3), amount(0)),
    }
    assert report["by_group"] == {
        ("A",): (amount(15), amount(10), amount(-5)),
        ("B",): (amount(11), None, amount(-11)),
    }
    assert report["absent_groups"] == [("B",)]
    assert report["net"] == amount(-16)


def test_changed_filter_input_and_decimal_precision():
    report = run("changed")
    assert report["where"] == {"true": 3, "false": 1, "unknown": 0}
    assert report["missing"] == ["S2"]
    assert report["output"]["distinct_keys"] == 3
    assert report["by_key"]["S3"] == (amount("11.25"), amount("11.25"), amount(0))
    assert report["by_group"][("B",)] == (amount("11.25"), amount("11.25"), amount(0))
    assert report["net"] == amount(-5)
    assert report["absent_groups"] == []


def test_duplicate_business_key_retains_bag():
    report = run("duplicate")
    assert report["input"] == {"rows": 5, "distinct_keys": 4, "null_keys": 0, "repeated": {"S1": 2}}
    assert report["output"] == {"rows": 3, "distinct_keys": 2, "null_keys": 0, "repeated": {"S1": 2}}
    assert report["where"] == {"true": 3, "false": 1, "unknown": 1}
    assert report["by_key"]["S1"] == (amount(14), amount(14), amount(0))
    assert report["baseline"].rows == [("A", amount(17))]
    assert report["identity"] == "key buckets only"
    assert report["net"] == amount(-16)


def test_null_business_key_retains_value_without_claiming_identity():
    report = run("null_key")
    assert report["input"]["null_keys"] == report["output"]["null_keys"] == 1
    assert report["input"]["distinct_keys"] == 4
    assert report["output"]["distinct_keys"] == 2
    assert report["identity"] == "key buckets only"
    assert report["by_group"][("C",)] == (amount("1.25"), amount("1.25"), amount(0))
    assert report["net"] == amount(-16)


def test_left_join_null_measure_vs_absence():
    report = run("left")
    assert report["right_input"] == {"rows": 3, "null_join_keys": 1}
    assert report["matches"] == {"K1": 1, "K2": 0, "K3": 1, "K4": 0}
    assert report["join"]["rows"] == 4
    assert report["missing"] == []
    assert report["absent_groups"] == []
    assert report["baseline"].rows == [("A", None), ("B", None), ("C", amount(0)), ("D", None)]
    assert report["by_group"][("A",)] == (None, None, None)
    assert report["by_group"][("B",)] == (None, None, None)
    assert report["by_group"][("C",)] == (amount(0), amount(0), amount(0))
    assert report["ordered"] is True


def test_left_join_then_filter_keeps_pre_filter_matches():
    report = run("left_filter")
    assert report["matches"] == {"K1": 1, "K2": 0, "K3": 1, "K4": 0}
    assert report["join"]["rows"] == 4
    assert report["where"] == {"true": 1, "false": 1, "unknown": 2}
    assert report["output"]["rows"] == report["output"]["distinct_keys"] == 1
    assert report["missing"] == ["K1", "K2", "K4"]
    assert report["absent_groups"] == [("A",), ("B",), ("D",)]
    assert report["baseline"].rows == [("C", amount(0))]
    assert report["by_group"][("A",)] == (None, None, None)


def test_changed_comparator_changes_only_comparison():
    case = CASES["warehouse"]
    with snapshot(case.setup) as connection:
        alternate = diagnose(connection, case.sql, case.key, "synthetic control",
                             (("S1", ("A",), amount(8)), ("S4", ("A",), amount(3))))
    assert alternate["baseline"] == run("warehouse")["baseline"]
    assert alternate["net"] == amount(-1)
    assert alternate["by_group"] == {("A",): (amount(11), amount(10), amount(-1))}
    assert alternate["missing"] == ["S2", "S3"]


@pytest.mark.parametrize("name", CASES)
def test_siblings_replay_on_fresh_typed_snapshot(name):
    report = run(name)
    with snapshot(CASES[name].setup) as connection:
        for checkpoint, sql in report["sql"].items():
            replay = read_result(connection, sql)
            original = report["checkpoints"][checkpoint]
            assert replay.columns == original.columns
            assert Counter(replay.rows) == Counter(original.rows)


@pytest.mark.parametrize(("sql", "expected"), [
    ("SELECT DISTINCT zone FROM scans", [("A",), ("B",)]),
    ("SELECT * FROM scans", [
        ("S1", "A", "OK", amount(7)), ("S2", "A", "BAD", amount(5)),
        ("S3", "B", None, amount(11)), ("S4", "A", "OK", amount(3)),
    ]),
    ("SELECT zone FROM scans", [("A",), ("A",), ("B",), ("A",)]),
    ("SELECT zone, COUNT(*) FROM scans GROUP BY zone", [("A", 3), ("B", 1)]),
    ("SELECT zone, SUM(units) FROM scans GROUP BY zone HAVING SUM(units) > 12", [("A", amount(15))]),
    ("SELECT scan_id, RANK() OVER (PARTITION BY zone ORDER BY units DESC) FROM scans",
     [("S1", 1), ("S2", 2), ("S3", 1), ("S4", 3)]),
    ("SELECT zone FROM scans UNION ALL SELECT zone FROM scans", [("A",)] * 6 + [("B",)] * 2),
    ("SELECT s.scan_id FROM scans s WHERE EXISTS (SELECT 1 FROM scans t WHERE t.zone=s.zone AND t.units>s.units)",
     [("S2",), ("S4",)]),
])
def test_independent_baseline_for_unsupported_shapes(sql, expected):
    with snapshot(SCANS) as connection:
        before = read_result(connection, sql)
        assert Counter(before.rows) == Counter(expected)
        with pytest.raises(Unsupported):
            generate(connection, sql, "scan_id")
        after = read_result(connection, sql)
        assert before.columns == after.columns
        assert Counter(before.rows) == Counter(after.rows)


@pytest.mark.parametrize("suffix", [" LIMIT 1", "; SELECT 1", " ORDER BY random()", " WITH ROLLUP"])
def test_reject_additional_operations(suffix):
    with snapshot(SCANS) as connection:
        with pytest.raises(Unsupported):
            generate(connection, CASES["warehouse"].sql.rstrip() + suffix, "scan_id")


def test_read_only_snapshot():
    with snapshot(SCANS) as connection:
        with pytest.raises(duckdb.TransactionException):
            connection.execute("UPDATE scans SET units = 0")


def test_all_removed_preserves_absent_vs_null():
    with snapshot(SCANS) as connection:
        sql = "SELECT zone, SUM(units) FROM scans WHERE status = 'missing' GROUP BY zone"
        report = diagnose(connection, sql, "scan_id", "pre-filter population")
    assert report["baseline"].rows == []
    assert report["where"] == {"true": 0, "false": 3, "unknown": 1}
    assert report["missing"] == ["S1", "S2", "S3", "S4"]
    assert report["absent_groups"] == [("A",), ("B",)]
    assert report["net"] == amount(-26)
