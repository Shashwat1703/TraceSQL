from base64 import b64encode
import json
import select
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from tracesql.web.debugger_api import CSV_LIMITS
from tracesql.web.debugger_examples import DIRECTORY, EXAMPLES, read_example


def call(base, action, payload, *, origin=None):
    request = Request(base + "/api/data-debugger/" + action, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", "Origin": origin or base})
    try:
        with urlopen(request, timeout=20) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def uploaded(name, raw):
    return {"name": name, "data": b64encode(raw).decode("ascii")}


@pytest.mark.parametrize("profile,version", [("native", "1.1"), ("csv-native", "1.2"), ("generalized", "1.3")])
def test_debugger_validation_and_canonical_report(servers, profile, version):
    local, public = servers["local"], servers["public-demo"]
    payload = read_example(profile)
    status, body = call(local, "validate", payload)
    assert status == 200
    ready = json.loads(body)
    assert ready["ready"] and ready["issues"] == []
    assert ready["outline"]["relations"] == ["mappings", "transactions"]
    assert ready["ingestion"]["outcome"] == "accepted"
    assert {file["rows"] for file in ready["ingestion"]["files"]} == {3}
    status, body = call(local, "run", payload)
    canonical = (DIRECTORY / f"{profile}.json").read_bytes()
    assert status == 200 and body == canonical
    report = json.loads(body)
    assert report["schema_version"] == version and report["status"] == "completed"
    if profile == "generalized":
        assert report["baseline_verification"] == "verified"
        assert report["grain"]["columns"] == ["tx_date", "product", "territory"]
        assert report["baseline"]["rows"] == [
            ["2026-11-05", "P001", "North", "20000.00"],
            ["2026-11-20", "P001", "North", "5000.00"],
        ]
    else:
        assert report["native"]["baseline_preserved"]
        assert report["native"]["reconciliation"]["net_change"] == "-10000.00"
    with urlopen(public + f"/data-debugger/examples/{profile}/report", timeout=10) as response:
        assert response.read() == canonical
    with urlopen(public + f"/data-debugger/examples/{profile}", timeout=10) as response:
        example = json.load(response)
        assert example["title"] == EXAMPLES[profile][0] and "files" not in example


def test_debugger_rejects_untrusted_origins_public_input_and_paths(servers):
    payload = read_example("generalized")
    for action in ("discover", "inspect", "validate", "run"):
        assert call(servers["public-demo"], action, payload)[0] == 404
        assert call(servers["local"], action, payload, origin="http://localhost:9")[0] == 403
    assert call(servers["local"], "discover", {"sql": "SELECT 1", "profile": "generalized", "path": "sample.csv"})[0] == 422
    payload["configuration"]["sources"][0]["path"] = "sample.csv"
    assert call(servers["local"], "run", payload)[0] == 422
    payload["files"][0]["name"] = "../sample.csv"
    assert json.loads(call(servers["local"], "run", payload)[1])["error"]["code"] == "invalid_filename"


@pytest.mark.parametrize("action", ["inspect", "validate", "run"])
def test_debugger_file_and_dataset_limits(servers, action):
    base = servers["local"]

    def send(files):
        payload = {"files": files}
        if action != "inspect":
            payload = read_example("generalized") | payload
        status, raw = call(base, action, payload)
        assert status == 413
        return json.loads(raw)["error"]["code"]

    assert send([uploaded("small.csv", b"id\na\n")] * (CSV_LIMITS.max_relations + 1)) == "relation_limit"
    assert send([uploaded("large.csv", b"x" * (CSV_LIMITS.max_file_bytes + 1))]) == "file_size_limit"
    maximum = uploaded("large.csv", b"x" * CSV_LIMITS.max_file_bytes)
    assert send([maximum, maximum, uploaded("small.csv", b"id\na\n")]) == "dataset_size_limit"


def test_typed_rows_headers_and_readiness_are_checked_again_at_run(servers):
    base = servers["local"]
    payload = read_example("generalized")
    files = [
        uploaded("bad.csv", b"id,x\n1\n"),
        uploaded("encoding.csv", b"id\n\xff\n"),
        uploaded("columns.csv", b"x," * CSV_LIMITS.max_columns + b"y\n"),
        uploaded("rows.csv", b"x\n" + b"b\n" * (CSV_LIMITS.max_rows + 1)),
    ]
    status, body = call(base, "inspect", {"files": files})
    assert status == 200
    assert [entry["issue"]["code"] for entry in json.loads(body)["files"]] == [
        "row_width", "invalid_utf8", "column_limit", "row_limit",
    ]
    payload["files"][0] = uploaded("transactions.csv",
                                   b"tx_id,tx_date,product,customer_id,amount\nT001,2026-11-05,P001,C001,10.001\n")
    for action in ("validate", "run"):
        status, raw = call(base, action, payload)
        failed = json.loads(raw)
        assert status == 200 and failed["ready"] is False
        assert failed["issues"][0]["code"] == "invalid_value"
        assert failed["issues"][0]["column"] == "amount"
        assert failed["issues"][0]["record"] == 2
    payload = read_example("generalized")
    payload["files"][0] = uploaded("transactions.csv", b"tx_id,tx_date,product,customer_id,amount\n" +
                                   b"T001,2026-11-05,P001,C001,10.00\n" * 1000)
    result = json.loads(call(base, "run", payload)[1])
    assert result["ingestion"]["outcome"] == "accepted"
    assert result["issues"][0]["code"] == "budget_source_rows"
    payload = read_example("generalized")
    payload["configuration"]["sources"].pop()
    payload["files"].pop()
    result = json.loads(call(base, "run", payload)[1])
    assert [issue["code"] for issue in result["issues"]] == ["missing_mapping"]
    assert result["issues"][0]["relation"] == "mappings"


def test_optional_typed_grain_reference_and_native_requirements(servers):
    base = servers["local"]
    payload = read_example("generalized")
    grain = payload["configuration"]["grain"]
    grain["reference"] = {
        "source_id": "synthetic-grain", "population": "Expected synthetic output keys",
        "types": ["DATE", "VARCHAR", "VARCHAR"],
        "rows": [["2026-11-05", "P001", "North"], ["2026-11-12", "P001", "North"]],
    }
    report = json.loads(call(base, "run", payload)[1])
    assert report["status"] == "completed"
    assert report["grain"]["absent_from_output"] == [["2026-11-12", "P001", "North"]]
    grain["reference"]["types"][0] = "VARCHAR"
    invalid = json.loads(call(base, "run", payload)[1])
    assert not invalid["ready"] and "exactly match" in invalid["issues"][0]["detail"]
    payload = read_example("native")
    payload["configuration"].pop("comparator")
    invalid = json.loads(call(base, "run", payload)[1])
    assert not invalid["ready"] and "comparator" in invalid["issues"][0]["detail"]


def test_cross_origin_partial_upload_receives_forbidden(servers):
    from http.client import HTTPConnection
    from urllib.parse import urlsplit

    server = urlsplit(servers["local"])
    connection = HTTPConnection(server.hostname, server.port, timeout=5)
    try:
        connection.putrequest("POST", "/api/data-debugger/validate")
        connection.putheader("Origin", "http://localhost:9")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", "2")
        connection.putheader("Connection", "close")
        connection.endheaders(b"{")
        # Exercise the headers/body scheduling gap on a real TCP connection.
        assert not select.select([connection.sock], [], [], 0.1)[0]
        connection.send(b"}")
        response = connection.getresponse()
        assert response.status == 403
        assert json.loads(response.read())["error"]["code"] == "local_origin_required"
    finally:
        connection.close()
