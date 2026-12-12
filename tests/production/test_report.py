import hashlib
import json

from tracesql.report import Coverage, Evidence, Status
from tracesql.static import analyze


def test_versioned_report_and_normalized_provenance():
    sql = "SELECT o.* FROM ops.orders o;\n"
    report = analyze(sql)
    encoded = report.to_json()
    assert encoded == analyze("\ufeff" + sql.replace("\n", "\r\n")).to_json()
    data = json.loads(encoded)
    assert data["schema_version"] == "1.0"
    assert data["mode"] == "static"
    assert data["status"] == Status.COMPLETED
    assert data["dialect"] == "databricks"
    assert data["parser"] == {"name": "sqlglot", "version": "30.40.0"}
    assert data["execution_engine"] is None
    assert data["coverage"]["execution"] == Coverage.NOT_APPLICABLE
    assert data["provenance"]["input_sha256"] == hashlib.sha256(sql.encode()).hexdigest()
    assert data["source_relations"] == [
        {"id": "relation:ops.orders", "kind": "catalog_unverified", "name": "ops.orders"}
    ]
    [finding] = data["findings"]
    assert finding["id"] == "s1/root/select_star[1]"
    assert finding["statement_id"] == "s1"
    assert finding["scope_id"] == "s1/root"
    assert finding["evidence"] == Evidence.STRUCTURAL_FACT
    assert finding["fragment"] == {"sql": "o.*", "clause": "SELECT", "precision": "regenerated"}
    assert finding["severity"] == "info"
    assert finding["confidence"] == "high"
    assert finding["limitations"] and finding["verification"] and finding["consequence"]
