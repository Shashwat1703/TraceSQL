"""Golden typed CSV cases with independent baseline and population expectations."""

from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import pytest

from tests.feasibility.native_cases import CASES, snapshot as independent_database
from tracesql import csv_ingest
from tracesql.csv_ingest import CsvLimits, CsvSource, ingest_csv
from tracesql.csv_native import run_csv_native
from tracesql.native import run_native
from tracesql.native_metrics import Comparator, ReferenceContribution
from tracesql.native_report import Column
from tracesql.report import Coverage, Status
from tracesql.static import analyze


FIXTURES = Path(__file__).parent.parent / "feasibility" / "fixtures" / "typed"
D = Decimal
MONTH = date(2026, 11, 1)
SCAN_SCHEMA = (
    Column("scan_id", "VARCHAR"), Column("zone", "VARCHAR"),
    Column("status", "VARCHAR"), Column("units", "DECIMAL(12,2)"),
)


def dataset(*sources, **options):
    return ingest_csv(sources, snapshot_id="November fixture", population="Synthetic input population", **options)


def write_source(directory, payload, columns=(Column("id", "VARCHAR"),), name="records", marker=r"\N",
                 completeness=None):
    path = directory / f"{name}.csv"
    path.write_bytes(payload)
    return CsvSource(name, path, columns, marker, completeness)


def assert_independent_baseline(report, case, expected):
    native = report.native
    assert native.original_sql == case.sql and native.baseline_preserved
    assert Counter(native.baseline.rows) == Counter(expected)
    with independent_database(case.setup) as database:
        cursor = database.execute(case.sql)
        assert native.baseline.columns == tuple(Column(item[0], str(item[1])) for item in cursor.description)
        assert Counter(cursor.fetchall()) == Counter(expected)
        for sibling in native.diagnostic_sql:
            database.execute(sibling.sql).fetchall()
        assert Counter(database.execute(case.sql).fetchall()) == Counter(expected)


def test_sales_uses_actual_csv_and_supplied_policy_comparator():
    sales = CsvSource("transactions", FIXTURES / "transactions.csv", (
        Column("tx_id", "VARCHAR"), Column("tx_date", "DATE"), Column("product", "VARCHAR"),
        Column("customer_id", "VARCHAR"), Column("amount", "DECIMAL(12,2)"),
    ), "__NULL__")
    mapping = CsvSource("mappings", FIXTURES / "mappings.csv",
                        (Column("customer_id", "VARCHAR"), Column("territory", "VARCHAR")), "__NULL__")
    loaded = dataset(sales, mapping, completeness="complete")
    case = CASES["sales"]
    comparator = Comparator("A07 synthetic sales policy", "PROJECT_SPEC A07", (
        ReferenceContribution("T001", (MONTH, "P001", "North"), D("10000.00")),
        ReferenceContribution("T002", (MONTH, "P001", "UNMAPPED"), D("20000.00")),
        ReferenceContribution("T003", (MONTH, "P001", "North"), D("5000.00")),
    ))
    report = run_csv_native(case.sql, loaded, "tx_id", comparator=comparator)
    assert report.status == Status.COMPLETED, report.gaps
    assert_independent_baseline(report, case, [(MONTH, "P001", "North", D("25000.00"))])
    assert report.ingestion.typed_snapshot_sha256 == report.native.snapshot.sha256
    assert {file.relation: file.rows for file in report.ingestion.files} == {"mappings": 3, "transactions": 3}
    assert [c.population.distinct_non_null_keys for c in report.native.checkpoints] == [3, 2, 2]
    assert {x.key: x.partner_matches for x in report.native.join_matches.by_key} == {"T001": 2, "T002": 0, "T003": 1}
    observed = {item.key: item.delta for item in report.native.reconciliation.by_key}
    assert observed == {"T001": D("10000.00"), "T002": D("-20000.00"), "T003": D("0.00")}
    assert report.native.reconciliation.net_change == D("-10000.00")
    unmapped = next(x for x in report.native.reconciliation.by_group if x.group[-1] == "UNMAPPED")
    assert unmapped.observed.state == "absent"
    assert report.to_json() == run_csv_native(case.sql, loaded, "tx_id", comparator=comparator).to_json()
    data = json.loads(report.to_json())
    assert data["schema_version"] == "1.2" and data["mode"] == "native"
    assert data["ingestion"]["outcome"] == "accepted"
    assert data["native"]["baseline"]["rows"] == [["2026-11-01", "P001", "North", "25000.00"]]
    assert str(FIXTURES) not in report.to_json()


def test_warehouse_complete_and_partial_share_results_but_have_different_populations():
    source = CsvSource("scans", FIXTURES / "warehouse.csv", SCAN_SCHEMA, "__NULL__", "complete")
    partial = replace(source, path=FIXTURES / "warehouse_partial.csv", completeness="partial")
    case = CASES["warehouse"]
    full_result = run_csv_native(case.sql, dataset(source, completeness="complete"), "scan_id")
    partial_result = run_csv_native(case.sql, dataset(partial), "scan_id")
    assert_independent_baseline(full_result, case, [("A", D("10.00"))])
    assert partial_result.status == Status.COMPLETED and partial_result.native.baseline == full_result.native.baseline
    assert (full_result.native.where.true, full_result.native.where.false, full_result.native.where.unknown) == (2, 1, 1)
    assert (partial_result.native.where.true, partial_result.native.where.false, partial_result.native.where.unknown) == (
        2, 1, 0,
    )
    assert full_result.native.reconciliation.net_change == D("-16.00")
    assert partial_result.native.reconciliation.net_change == D("-5.00")
    assert partial_result.native.snapshot.completeness == partial_result.ingestion.completeness == "partial"
    assert partial_result.ingestion.files[0].completeness == "partial"
    assert partial_result.ingestion.typed_snapshot_sha256 != full_result.ingestion.typed_snapshot_sha256


def test_projection_with_renamed_unicode_columns_and_exact_csv_text(tmp_path, monkeypatch):
    monkeypatch.setattr(csv_ingest, "CHUNK_BYTES", 1)
    raw = (
        "\ufeffRef,Étiquette,Décision\r\n"
        '01,"café, ""dock""\r\nseconde ligne",keep\r\n'
        '01,"",keep\r\n'
        '1,"<null>",drop\r\n'
        "<null>,<null>,keep\r\n"
        " 2 ,space,<null>\r\n"
    ).encode("utf-8")
    source = write_source(tmp_path, raw, (
        Column("Ref", "VARCHAR"), Column("Étiquette", "VARCHAR"), Column("Décision", "VARCHAR"),
    ), name="Receiving Data", marker="<null>")
    loaded = dataset(source)
    [relation] = loaded.snapshot.relations
    assert relation.rows == (
        ("01", 'café, "dock"\r\nseconde ligne', "keep"),
        ("01", "", "keep"), ("1", None, "drop"), (None, None, "keep"), (" 2 ", "space", None),
    )
    [file] = loaded.validation.files
    assert file.file_sha256 == sha256(raw).hexdigest() and file.file_bytes == len(raw)
    sql = 'SELECT r."Étiquette" AS note FROM "Receiving Data" r WHERE r."Décision" = \'keep\''
    report = run_csv_native(sql, loaded, "Ref")
    assert report.status == Status.COMPLETED, report.gaps
    assert Counter(report.native.baseline.rows) == Counter([('café, "dock"\r\nseconde ligne',), ("",), (None,)])
    assert report.native.baseline.columns == (Column("note", "VARCHAR"),)
    assert report.native.original_sql == sql and report.native.baseline_preserved
    assert report.native.shape == "projection_filter" and report.native.reconciliation is None
    assert [step.population.rows for step in report.native.checkpoints] == [5, 5, 3]
    assert report.native.attribution == "key_buckets_only"
    assert report.native.checkpoints[-1].population.null_key_rows == 1
    assert {item.key: item.rows for item in report.native.checkpoints[-1].population.repeated_keys} == {"01": 2}
    assert {flow.key for flow in report.native.key_flow if flow.eliminated_at == "where"} == {"1", " 2 "}
    assert (report.native.where.true, report.native.where.false, report.native.where.unknown) == (3, 1, 1)


@pytest.mark.parametrize(("raw", "kind", "code", "record", "column"), [
    (b"id\n2026-02-30\n", "DATE", "invalid_value", 2, "id"),
    (b"id\n20261101\n", "DATE", "invalid_value", 2, "id"),
    (b"id\n100.00\n", "DECIMAL(4,2)", "invalid_value", 2, "id"),
    (b"id\n1.001\n", "DECIMAL(4,2)", "invalid_value", 2, "id"),
    (b"id\n1.000\n", "DECIMAL(4,2)", "invalid_value", 2, "id"),
    (b"id\n1e1\n", "DECIMAL(4,2)", "invalid_value", 2, "id"),
    (b"id\n\n", "VARCHAR", "row_width", 2, None),
    (b"id\nx,extra\n", "VARCHAR", "row_width", 2, None),
    (b"id\nx\x00\n", "VARCHAR", "nul_character", 2, None),
    (b"id\nx\"y\n", "VARCHAR", "invalid_quoting", 2, None),
    (b"id\n\"x\"tail\n", "VARCHAR", "invalid_quoting", 2, None),
    (b"id\n\"unclosed", "VARCHAR", "invalid_quoting", 2, None),
    (b"id\n\xff\n", "VARCHAR", "invalid_utf8", None, None),
    (b"id\n\xe2\x82", "VARCHAR", "invalid_utf8", None, None),
    (b"\xef\xbb", "VARCHAR", "invalid_utf8", None, None),
    (b"unexpected\nx\n", "VARCHAR", "header_mismatch", 1, None),
    (b"id,ID\nx,y\n", "VARCHAR", "duplicate_header", 1, None),
    (b"", "VARCHAR", "missing_header", 1, None),
])
def test_bad_files_are_atomic_and_locatable(tmp_path, raw, kind, code, record, column):
    source = write_source(tmp_path, raw, (Column("id", kind),))
    result = dataset(source)
    assert result.snapshot is None and result.validation.outcome == "rejected"
    assert result.validation.files == () and result.validation.typed_snapshot_sha256 is None
    [issue] = result.validation.issues
    assert (issue.code, issue.relation, issue.record, issue.column) == (code, "records", record, column)


def test_exact_header_order_short_rows_and_header_only(tmp_path):
    columns = (Column("id", "VARCHAR"), Column("note", "VARCHAR"))
    source = write_source(tmp_path, b"id,note\r\n", columns)
    assert dataset(source).snapshot.relations[0].rows == ()
    source.path.write_bytes(b"note,id\n")
    assert dataset(source).validation.issues[0].code == "header_mismatch"
    source.path.write_bytes(b"id,note\r\nshort\r\n")
    issue = dataset(source).validation.issues[0]
    assert issue.code == "row_width" and issue.record == 2


def test_ambiguous_identifiers_and_invalid_manifest_fail_before_reading(tmp_path, monkeypatch):
    source = write_source(tmp_path, b"id\n001\n")
    other = write_source(tmp_path, b"id\n002\n", name="other")
    assert dataset(source, replace(other, relation="RECORDS")).validation.issues[0].code == "duplicate_relation"
    assert dataset(source, replace(source, relation="other")).validation.issues[0].code == "duplicate_file"
    assert dataset(replace(source, columns=(Column("id", "VARCHAR"), Column("ID", "VARCHAR")))).validation.issues[
        0
    ].code == "duplicate_column"

    def forbidden(*_args):
        pytest.fail("invalid manifest must fail before filesystem inspection")

    monkeypatch.setattr(csv_ingest, "inspect_files", forbidden)
    assert dataset(replace(source, null_marker="")).validation.issues[0].code == "invalid_null_marker"
    assert dataset(replace(source, columns=(Column("id", "TIMESTAMP"),))).validation.issues[0].code == (
        "invalid_column_schema"
    )
    assert dataset(replace(source, completeness="partial"), completeness="complete").validation.issues[0].code == (
        "conflicting_completeness"
    )


def test_all_resource_limits_and_exact_byte_boundaries(tmp_path):
    raw = b"id\nabcde\n"
    first = write_source(tmp_path, raw)
    second = write_source(tmp_path, raw, name="second")
    wide = write_source(tmp_path, b"id,value\nabcde,x\n", name="wide",
                        columns=(Column("id", "VARCHAR"), Column("value", "VARCHAR")))
    for sources, limits, code in (
        ((first,), CsvLimits(max_file_bytes=len(raw) - 1), "file_size_limit"),
        ((first, second), CsvLimits(max_dataset_bytes=2 * len(raw) - 1), "dataset_size_limit"),
        ((first, second), CsvLimits(max_relations=1), "relation_limit"),
        ((first, second), CsvLimits(max_rows=1), "row_limit"),
        ((wide,), CsvLimits(max_columns=1), "column_limit"),
        ((first,), CsvLimits(max_field_chars=4), "field_limit"),
        ((first,), CsvLimits(max_rows=0), "invalid_limit"),
    ):
        result = dataset(*sources, limits=limits)
        assert result.snapshot is None and result.validation.issues[0].code == code
    at_boundary = dataset(first, second, limits=CsvLimits(
        max_file_bytes=len(raw), max_dataset_bytes=len(raw) * 2, max_rows=2,
        max_relations=2, max_columns=1, max_field_chars=5,
    ))
    assert at_boundary.validation.outcome == "accepted"
    wide.path.write_bytes(b"id,value,extra\n")
    assert dataset(wide, limits=CsvLimits(max_columns=2)).validation.issues[0].code == "column_limit"


def test_stream_checks_actual_bytes_even_without_current_file_metadata():
    stream = BytesIO(b"id\n001\n002\n")
    state = csv_ingest.CsvRead()
    limits = CsvLimits(max_file_bytes=100, max_dataset_bytes=10)
    with pytest.raises(csv_ingest.InputIssue) as error:
        list(state.chunks(stream, 3, limits, "records"))
    assert error.value.issue.code == "dataset_size_limit"
    assert stream.tell() == 8  # Seven remaining bytes plus one overflow byte.


def test_typed_identity_ignores_file_bytes_order_but_keeps_multiplicity(tmp_path):
    first = write_source(tmp_path, b"id\n001\n002\n001\n")
    other = write_source(tmp_path, b"id\n003\n", name="other")
    initial = dataset(first, other)
    first.path.write_bytes(b"\xef\xbb\xbfid\r\n002\r\n\"001\"\r\n001\r\n")
    permuted = dataset(other, first)
    assert permuted.validation.typed_snapshot_sha256 == initial.validation.typed_snapshot_sha256
    assert permuted.validation.files[1].file_sha256 != initial.validation.files[1].file_sha256
    assert permuted.validation.files[0].file_sha256 == initial.validation.files[0].file_sha256
    first.path.write_bytes(b"id\n001\n002\n")
    assert dataset(other, first).validation.typed_snapshot_sha256 != initial.validation.typed_snapshot_sha256


def test_rejected_second_relation_never_executes_sql(tmp_path, monkeypatch):
    from tracesql import csv_native

    good = write_source(tmp_path, b"id\n001\n")
    bad = write_source(tmp_path, b"id\n\"broken", name="other")
    ingestion = dataset(good, bad)

    def forbidden(*_args, **_kwargs):
        pytest.fail("rejected ingestion must not invoke the native engine")

    monkeypatch.setattr(csv_native, "run_native", forbidden)
    report = run_csv_native("SELECT id FROM records", ingestion, "id")
    assert report.status == Status.REJECTED and report.native is None
    assert report.coverage["execution"] == Coverage.NOT_ASSESSED
    data = json.loads(report.to_json())
    assert data["ingestion"]["files"] == [] and data["ingestion"]["issues"][0]["relation"] == "other"
    assert "broken" not in report.to_json()
    assert str(tmp_path) not in report.to_json()


def test_file_change_at_handoff_fails_without_snapshot(tmp_path, monkeypatch):
    source = write_source(tmp_path, b"id\n1\n")
    inspect = csv_ingest.inspect_files

    def change_after_check(*args):
        plan = inspect(*args)
        source.path.write_bytes(b"id\n1\n2\n")
        return plan

    monkeypatch.setattr(csv_ingest, "inspect_files", change_after_check)
    loaded = dataset(source)
    assert loaded.snapshot is None and loaded.validation.outcome == "failed"
    assert loaded.validation.issues[0].code == "file_changed"
    report = run_csv_native("SELECT id FROM records", loaded, "id")
    assert report.status == Status.FAILED and report.coverage["execution"] == Coverage.NOT_ASSESSED


def test_static_and_direct_native_shapes_remain_compatible(tmp_path):
    source = write_source(tmp_path, b"id\n001\n")
    loaded = dataset(source)
    sql = "SELECT id FROM records"
    static = json.loads(analyze(sql).to_json())
    native = json.loads(run_native(sql, loaded.snapshot, "id").to_json())
    integrated = json.loads(run_csv_native(sql, loaded, "id").to_json())
    assert static["schema_version"] == "1.0" and "ingestion" not in static
    assert native["schema_version"] == "1.1" and "ingestion" not in native
    assert integrated.pop("schema_version") == "1.2"
    native.pop("schema_version")
    integrated.pop("ingestion")
    assert integrated["coverage"].pop("ingestion") == "complete"
    assert integrated == native

    unsupported = run_csv_native("SELECT DISTINCT id FROM records", loaded, "id")
    assert unsupported.status == Status.UNSUPPORTED and unsupported.ingestion.outcome == "accepted"
    assert unsupported.coverage["execution"] == Coverage.NOT_ASSESSED


def test_ingestion_accepts_more_sources_than_a_query_needs(tmp_path):
    sources = [write_source(tmp_path, b"id\n001\n", name=name) for name in ("alpha", "beta", "gamma")]
    loaded = dataset(*sources)
    report = run_csv_native("SELECT id FROM beta", loaded, "id")
    assert report.status == Status.COMPLETED
    assert report.native.baseline.rows == (("001",),)
    assert {item.relation for item in report.ingestion.files} == {"alpha", "beta", "gamma"}
    assert [item.name for item in report.source_relations] == ["beta"]
