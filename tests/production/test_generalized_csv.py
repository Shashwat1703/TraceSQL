"""Run the actual local CLI and exercise the atomic CSV handoff."""

from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

from tracesql import generalized
from tracesql.csv_ingest import CsvSource, ingest_csv
from tracesql.csv_native import run_csv_native
from tracesql.diagnose_cli import parse_manifest
from tracesql.generalized import PlannerLimits, run_csv_generalized
from tracesql.native import run_native
from tracesql.native_report import Column
from tracesql.report import Coverage, Status
from tracesql.static import analyze


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "generalized"


def test_actual_csv_cli_example_outputs_typed_deterministic_v13():
    sql_file = EXAMPLE / "sales.sql"
    manifest_file = EXAMPLE / "sales.json"
    dataset, key, grain, selection, limits = parse_manifest(
        json.loads(manifest_file.read_text(encoding="utf-8")), manifest_file.parent,
    )
    sql = sql_file.read_bytes().decode("utf-8")
    report = run_csv_generalized(sql, dataset, business_key=key, grain=grain, checkpoints=selection, limits=limits)
    actual = subprocess.run(
        [sys.executable, "-m", "tracesql.cli", "diagnose", str(sql_file), "--manifest", str(manifest_file)],
        capture_output=True, check=True, timeout=20,
    )
    assert actual.stderr == b""
    assert actual.stdout.decode("utf-8") == report.to_json()
    output = json.loads(actual.stdout)
    assert output["schema_version"] == "1.3" and output["mode"] == "generalized"
    assert output["ingestion_outcome"] == "accepted" and output["coverage"]["ingestion"] == "complete"
    assert output["snapshot"]["sha256"] == output["ingestion"]["typed_snapshot_sha256"]
    assert output["baseline"]["rows"] == [
        ["2026-11-05", "P001", "North", "20000.00"],
        ["2026-11-20", "P001", "North", "5000.00"],
    ]
    assert output["grain"]["outcome"] == "satisfied"
    assert {c.key: c.amount.value for c in report.contributions[0].by_key_and_group} == {
        "T001": Decimal("20000.00"), "T003": Decimal("5000.00"),
    }
    assert str(ROOT) not in report.to_json()


def test_accepted_csv_can_be_over_execution_budget_and_existing_modes_are_compatible(tmp_path):
    file = tmp_path / "events.csv"
    file.write_bytes(b"id\nA\nB\n")
    source = CsvSource("events", file, (Column("id", "VARCHAR"),), r"\N")
    data = ingest_csv((source,), snapshot_id="small", population="Synthetic input")
    sql = "SELECT e.id FROM events e"
    rejected = run_csv_generalized(sql, data, limits=PlannerLimits(source_rows=1))
    assert rejected.status == Status.REJECTED
    assert rejected.gaps[0].code == "budget_source_rows"
    assert rejected.coverage["ingestion"] == Coverage.COMPLETE
    assert rejected.coverage["execution"] == Coverage.NOT_ASSESSED
    reports = (
        analyze(sql), run_native(sql, data.snapshot, "id"), run_csv_native(sql, data, "id"),
        run_csv_generalized(sql, data),
    )
    assert [json.loads(item.to_json())["schema_version"] for item in reports] == ["1.0", "1.1", "1.2", "1.3"]
    assert all(item.status == Status.COMPLETED for item in reports)


def test_invalid_or_tampered_csv_never_enters_execution(tmp_path, monkeypatch):
    good = tmp_path / "valid.csv"
    bad = tmp_path / "invalid.csv"
    good.write_bytes(b"id\nA\n")
    bad.write_bytes(b'id\n"never closed\n')
    source = CsvSource("events", good, (Column("id", "VARCHAR"),), r"\N")
    invalid = replace(source, relation="broken", path=bad)
    data = ingest_csv((source, invalid), snapshot_id="small", population="Synthetic input")
    monkeypatch.setattr(generalized, "execute", lambda *args: (_ for _ in ()).throw(AssertionError("executed")))
    sql = "SELECT id FROM events"
    report = run_csv_generalized(sql, data)
    assert report.status == Status.REJECTED and report.snapshot is None
    assert report.gaps[0].code == "invalid_quoting" and report.ingestion_outcome == "rejected"
    assert "never closed" not in report.to_json() and str(tmp_path) not in report.to_json()
    data = ingest_csv((source,), snapshot_id="small", population="Synthetic input")
    tampered = replace(data, snapshot=replace(data.snapshot, id="changed"))
    report = run_csv_generalized(sql, tampered)
    assert report.status == Status.FAILED and report.gaps[0].code == "snapshot_provenance_mismatch"


def test_static_cli_does_not_import_duckdb():
    script = """
import sys
from tracesql.cli import main
code = main(["analyze", "tests/production/fixtures/ordinary.sql", "--json"])
assert "duckdb" not in sys.modules
raise SystemExit(code)
"""
    run = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, check=True, timeout=20)
    assert json.loads(run.stdout)["schema_version"] == "1.0"
    assert run.stderr == b""
