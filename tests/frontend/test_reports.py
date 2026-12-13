import copy
import json
from pathlib import Path

import pytest

from tracesql.web.reports import adapt_report, state

REPORTS = Path(__file__).resolve().parents[2] / "examples/static/reports"


def test_static_preview_preserves_coverage_codes_and_evidence():
    report = json.loads((REPORTS / "incomplete.json").read_text(encoding="utf-8"))
    view = adapt_report(report)
    assert view.raw == report
    assert "partial" in view.signals
    assert {item["code"] for item in view.gaps} >= {gap["code"] for gap in report["gaps"]}
    assert not view.checkpoints
    assert not ({"data_observation", "verification_failed"} & set(view.signals))
    assert state("data_dependent") != state("data_observation")


@pytest.mark.parametrize("version", ["1.1", "1.2"])
def test_native_checkpoint_rows_and_provenance_use_contract_fields(version):
    native = {
        "attribution": "key_buckets_only",
        "snapshot": {"completeness": "partial", "sha256": "fixture-digest"},
        "reconciliation": {"comparator": {"kind": "supplied"}},
        "checkpoints": [{"id": "where", "population": {"rows": 0, "null_key_rows": 0}}],
    }
    report = {
        "mode": "native", "schema_version": version, "status": "completed",
        "coverage": {"instrumentation": "complete"}, "native": native,
        "provenance": {"profile": "test"}, "parser": {"name": "sqlglot"},
    }
    if version == "1.2":
        report["ingestion"] = {"outcome": "accepted", "typed_snapshot_sha256": "fixture-digest"}
    view = adapt_report(report)
    assert view.checkpoints == ({"id": "where", "rows": 0, "null_keys": 0, "attribution": "key_buckets_only"},)
    assert set(view.signals) == {"partial_population", "limited_attribution", "data_observation"}
    assert view.provenance["Snapshot"] == native["snapshot"]
    assert view.provenance["Comparator"] == native["reconciliation"]["comparator"]
    assert view.provenance.get("Ingestion") == report.get("ingestion")


def test_generalized_missing_attribution_and_failed_verification_are_distinct():
    report = {
        "mode": "generalized", "schema_version": "1.3", "status": "completed",
        "coverage": {"attribution": "unsupported"}, "baseline_verification": "verified",
        "snapshot_sha256": "fixture-digest", "provenance": {}, "parser": {},
        "checkpoints": [{"id": "output", "rows": 2, "attribution": "unavailable", "business_key": None}],
        "scopes": [],
    }
    view = adapt_report(report)
    assert view.checkpoints[0]["null_keys"] is None
    assert set(view.signals) == {"data_observation", "unavailable_attribution"}
    assert view.provenance["Snapshot digest"] == "fixture-digest"

    failed = copy.deepcopy(report)
    failed.update(status="failed", coverage={}, checkpoints=[], baseline_verification="failed")
    assert adapt_report(failed).signals == ("verification_failed",)
    failed.update(baseline_verification="not_assessed", gaps=[{
        "code": "engine_execution_failed", "detail": "verification failed and timeout",
    }])
    assert adapt_report(failed).signals == ()
    failed.update(status="rejected", gaps=[{"code": "budget_sql_chars"}])
    assert adapt_report(failed).signals == ("resource_limit",)


def test_unsupported_version_mode_pair_is_rejected():
    with pytest.raises(ValueError, match="Unsupported TraceSQL report contract"):
        adapt_report({"schema_version": "1.1", "mode": "static", "status": "completed"})
