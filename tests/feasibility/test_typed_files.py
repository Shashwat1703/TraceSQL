"""Independent expectations for the T009-C file and population gate."""

from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import duckdb
import pytest

from native_cases import CASES, snapshot
from native_probe import diagnose
from typed_files import Extract, InputError, load_snapshot

FIXTURES = Path(__file__).parent / "fixtures" / "typed"
WAREHOUSE = Extract("scans", FIXTURES / "warehouse.csv", (
    ("scan_id", "VARCHAR"), ("zone", "VARCHAR"), ("status", "VARCHAR"), ("units", "DECIMAL(12,2)"),
), "scan_id", "nov", "complete")
TRANSACTIONS = Extract("transactions", FIXTURES / "transactions.csv", (
    ("tx_id", "VARCHAR"), ("tx_date", "DATE"), ("product", "VARCHAR"),
    ("customer_id", "VARCHAR"), ("amount", "DECIMAL(12,2)"),
), "tx_id", "nov", "complete")
MAPPINGS = Extract("mappings", FIXTURES / "mappings.csv", (
    ("customer_id", "VARCHAR"), ("territory", "VARCHAR"),
), "customer_id", "nov", "complete")
EDGE = Extract("dock_events", FIXTURES / "edge.csv", (
    ("ref", "VARCHAR"), ("note", "VARCHAR"), ("amount", "DECIMAL(12,2)"),
    ("day", "DATE"), ("seen", "TIMESTAMP"),
), "ref", "nov", "complete")
EDGE_ROWS = [
    ("01", "", Decimal("0.10"), date(2026, 11, 5), None),
    ("1", 'east, "dock"\nsecond line', Decimal("9.90"), date(2026, 11, 6),
     datetime(2026, 11, 6, 12, 34, 56, 123456)),
    ("1", 'east, "dock"\nsecond line', Decimal("9.90"), date(2026, 11, 6),
     datetime(2026, 11, 6, 12, 34, 56, 123456)),
    (None, None, Decimal("-0.10"), date(2026, 11, 7), None),
    ("01", "other", Decimal("100.00"), date(2026, 11, 8), None),
]


def check_edge(db, report):
    rel = db.table("dock_events")
    assert list(zip(rel.columns, map(str, rel.types))) == list(EDGE.columns)
    expected = Counter(EDGE_ROWS)
    assert Counter(rel.fetchall()) == expected
    assert all(row[2].as_tuple().exponent == -2 for row in rel.fetchall())
    assert report["rows"] == 5
    assert report["duplicate_rows"] == 1
    assert report["key"] == {"column": "ref", "nulls": 1, "repeated": {"01": 2, "1": 2}}
    print("edge:", report, sorted(expected.items(), key=repr))


def test_edge_csv():
    with load_snapshot([EDGE], ["dock_events"]) as (db, report):
        check_edge(db, report["files"][0])


def report_case(db, case):
    return diagnose(db, case.sql, case.key, case.comparator, case.reference)


@pytest.mark.parametrize("file_format", ["csv", "parquet"])
@pytest.mark.parametrize("name, extracts, net", [
    ("warehouse", [WAREHOUSE], Decimal("-16.00")),
    ("sales", [TRANSACTIONS, MAPPINGS], Decimal("-10000.00")),
])
def test_native_parity(name, extracts, net, file_format, tmp_path):
    case = CASES[name]
    relations = [item.relation for item in extracts]
    with snapshot(case.setup) as reference:
        if file_format == "parquet":
            parquet = []
            for item in extracts:
                path = tmp_path / f"{item.relation}.parquet"
                reference.table(item.relation).write_parquet(str(path))
                parquet.append(replace(item, path=path))
            extracts = parquet
        with load_snapshot(extracts, relations) as (db, metadata):
            check_native_parity(name, case, relations, net, reference, db, metadata)


def check_native_parity(name, case, relations, net, reference, db, metadata):
    for relation in relations:
        actual = db.table(relation)
        expected = reference.table(relation)
        assert actual.columns == expected.columns
        assert actual.types == expected.types
        assert Counter(actual.fetchall()) == Counter(expected.fetchall())
    actual = report_case(db, case)
    expected = report_case(reference, case)
    for field in ("baseline", "checkpoints"):
        left, right = actual.pop(field), expected.pop(field)
        if field == "baseline":
            left, right = {"baseline": left}, {"baseline": right}
        assert left.keys() == right.keys()
        for part in left:
            assert left[part].columns == right[part].columns
            assert Counter(left[part].rows) == Counter(right[part].rows)
    assert actual == expected
    assert actual["net"] == net
    assert actual["baseline_equal"] and actual["groups_reconciled"]
    print(name, metadata, actual["input"], actual["output"], actual["where"], actual["matches"],
          actual["by_group"], actual["net"])


def test_partial_population():
    partial = replace(WAREHOUSE, path=FIXTURES / "warehouse_partial.csv", coverage="partial")
    case = CASES["warehouse"]
    with load_snapshot([partial], ["scans"]) as (db, metadata), snapshot(case.setup) as reference:
        actual, full = report_case(db, case), report_case(reference, case)
        assert actual["baseline"] == full["baseline"]
        assert actual["input"]["rows"] == 3
        assert actual["where"] == {"true": 2, "false": 1, "unknown": 0}
        assert full["where"]["unknown"] == 1
        assert actual["net"] == Decimal("-5.00")
        assert actual["missing"] == ["S2"]
        assert metadata["limitations"] == ["scans: declared partial population"]
        assert metadata["completeness_verified"] is False
        print("partial:", metadata, actual["where"], actual["net"])


def test_missing_metadata():
    extract = replace(EDGE, key=None, snapshot=None, coverage=None)
    with load_snapshot([extract], ["dock_events"]) as (db, report):
        assert report["files"][0]["key"] is None
        assert report["files"][0]["rows"] == 5
        assert report["completeness_verified"] is False
        assert report["limitations"] == [
            "dock_events: business key unspecified",
            "dock_events: snapshot unspecified",
            "dock_events: coverage unspecified",
        ]
        assert db.table("dock_events").count("*").fetchall() == [(5,)]
        print("missing metadata:", report)


@pytest.mark.parametrize("manifest, required, error", [
    ([WAREHOUSE, replace(WAREHOUSE, relation="SCANS")], ["scans"], "ambiguous relation"),
    ([WAREHOUSE, replace(WAREHOUSE, relation="backup")], ["scans", "backup"], "file reused"),
    ([TRANSACTIONS], ["transactions", "mappings"], "missing.*mappings"),
    ([WAREHOUSE], ["Scans"], "missing.*Scans.*unexpected.*scans"),
    ([WAREHOUSE], ["scans", "SCANS"], "ambiguous required"),
    ([TRANSACTIONS, replace(MAPPINGS, snapshot="dec")], ["transactions", "mappings"], "snapshot mismatch"),
    ([replace(WAREHOUSE, key="absent")], ["scans"], "unknown business key"),
    ([replace(WAREHOUSE, columns=(("scan_id", "FLOAT"),))], ["scans"], "unsupported type"),
    ([replace(WAREHOUSE, columns=(("x", "VARCHAR"), ("X", "VARCHAR")))], ["scans"], "ambiguous column"),
])
def test_bad_manifest(manifest, required, error):
    with pytest.raises(InputError, match=error) as rejected, load_snapshot(manifest, required):
        pytest.fail("bad manifest accepted")
    print("rejected manifest:", rejected.value)


@pytest.mark.parametrize("payload, error", [
    ("scan_id,zone,status,units\nS1,A,OK\n", "record 2.*expected 4 fields"),
    ("scan_id,zone,status,units\nS1,A,OK,7.00,surplus\n", "record 2.*expected 4 fields"),
    ("scan_id,zone,status,units\nS1,A,OK,7.00\n\n", "record 3.*expected 4 fields"),
    ('scan_id,zone,status,units\nS1,A,"unclosed,7.00', "CSV syntax"),
    ('scan_id,zone,status,units\nS1,A,O"K,7.00', "record 2.*invalid quoting"),
    ("scan_id,zone,status,units\nS1,A,OK,invalid\n", "record 2.*units.*DECIMAL"),
    ("scan_id,zone,status,units\nS1,A,OK,0.001\n", "record 2.*units.*DECIMAL"),
    ("scan_id,zone,status,units\nS1,A,OK,10000000000.00\n", "record 2.*units.*DECIMAL"),
    ("scan_id,zone,status,units\nS1,A,OK,\n", "record 2.*units.*DECIMAL"),
    ("scan_id,zone,units\n", "header mismatch"),
    ("scan_id,zone,status,units,surprise\n", "header mismatch"),
    ("scan_id,zone,units,status\n", "header mismatch"),
    ("scan_id,zone,status,status\n", "header mismatch"),
    ("", "missing header"),
    (b"\xff", "UTF-8"),
])
def test_bad_csv(tmp_path, payload, error):
    path = tmp_path / "bad.csv"
    path.write_bytes(payload if isinstance(payload, bytes) else payload.encode())
    with pytest.raises(InputError, match=error) as rejected, load_snapshot(
        [replace(WAREHOUSE, path=path)], ["scans"]
    ):
        pytest.fail("invalid CSV accepted")
    print("rejected CSV:", sha256(path.read_bytes()).hexdigest(), rejected.value)


@pytest.mark.parametrize("day, seen, error", [
    ("2026-02-30", "__NULL__", "day.*DATE"),
    ("2026-11-06", "2026-11-06 12:34:56+02:00", "seen.*TIMESTAMP"),
    ("2026-11-06", "2026-11-06 12:34:56.1234567", "seen.*TIMESTAMP"),
])
def test_bad_temporal(tmp_path, day, seen, error):
    path = tmp_path / "typed.csv"
    path.write_text(f"ref,note,amount,day,seen\n1,n,0.10,{day},{seen}\n", encoding="utf-8")
    with pytest.raises(InputError, match=error) as rejected, load_snapshot(
        [replace(EDGE, path=path)], ["dock_events"]
    ):
        pytest.fail("invalid temporal value accepted")
    print("rejected temporal:", sha256(path.read_bytes()).hexdigest(), rejected.value)


def test_csv_header_only_zero_rows(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("scan_id,zone,status,units\n", encoding="utf-8")
    with load_snapshot([replace(WAREHOUSE, path=path)], ["scans"]) as (db, metadata):
        assert metadata["files"][0]["rows"] == 0
        assert db.table("scans").fetchall() == []
        assert metadata["completeness_verified"] is False


def test_parquet_round_trip_and_schema_mismatch(tmp_path):
    path = tmp_path / "edge.parquet"
    # The writer uses separately declared Python values, never the CSV loader.
    with duckdb.connect() as writer:
        writer.execute("CREATE TABLE control(ref VARCHAR, note VARCHAR, amount DECIMAL(12,2), day DATE, seen TIMESTAMP)")
        writer.executemany("INSERT INTO control VALUES (?, ?, ?, ?, ?)", EDGE_ROWS)
        writer.table("control").write_parquet(str(path))
    spec = replace(EDGE, path=path)
    with load_snapshot([spec], ["dock_events"]) as (db, metadata):
        check_edge(db, metadata["files"][0])
    incompatible = replace(spec, columns=EDGE.columns[:2] + (("amount", "DECIMAL(12,3)"),) + EDGE.columns[3:])
    with pytest.raises(InputError, match="Parquet schema mismatch") as rejected, load_snapshot(
        [incompatible], ["dock_events"]
    ):
        pytest.fail("incompatible Parquet schema accepted")
    print("rejected Parquet:", rejected.value)


def test_bad_parquet(tmp_path):
    path = tmp_path / "broken.parquet"
    path.write_bytes(b"PAR1")
    with pytest.raises(InputError, match="Parquet|parquet") as rejected, load_snapshot(
        [replace(EDGE, path=path)], ["dock_events"]
    ):
        pytest.fail("invalid Parquet accepted")
    print("rejected Parquet:", sha256(path.read_bytes()).hexdigest(), rejected.value)


def test_parquet_literal_path_only(tmp_path):
    path = tmp_path / "ambiguous[01].parquet"
    path.write_bytes(b"PAR1")
    with pytest.raises(InputError, match="literal path") as rejected, load_snapshot(
        [replace(EDGE, path=path)], ["dock_events"]
    ):
        pytest.fail("glob-like Parquet path accepted")
    print("rejected Parquet path:", rejected.value)


def test_multi_file_snapshot_rejected_atomically(tmp_path):
    path = tmp_path / "bad_mappings.csv"
    path.write_text("customer_id,territory\nC001,North\nC003\n", encoding="utf-8")
    with pytest.raises(InputError, match="mappings record 3") as rejected, load_snapshot(
        [TRANSACTIONS, replace(MAPPINGS, path=path)], ["transactions", "mappings"]
    ):
        pytest.fail("partially validated snapshot exposed")
    print("rejected snapshot:", sha256(path.read_bytes()).hexdigest(), rejected.value)


def test_custom_null_and_wide_decimal(tmp_path):
    path = tmp_path / "wide.csv"
    maximum = "999999999999999999999999999999999999.99"
    path.write_text(f'item,amount,note\n01,{maximum},__NULL__\n1,NA,"NA"\n', encoding="utf-8")
    spec = Extract("custom", path, (("item", "VARCHAR"), ("amount", "DECIMAL(38,2)"),
                                  ("note", "VARCHAR")), "item", "nov", None, null_marker="NA")
    with load_snapshot([spec], ["custom"]) as (db, metadata):
        assert Counter(db.table("custom").fetchall()) == Counter([
            ("01", Decimal(maximum), "__NULL__"), ("1", None, None),
        ])
        print("wide decimal:", metadata, maximum)
