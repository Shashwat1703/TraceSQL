"""The loopback transport returns the engine's canonical syntax report, including locations."""

import json
from urllib.request import Request, urlopen

import pytest

from tracesql.static import analyze


@pytest.mark.parametrize("sql", [
    "SELECT * orders", "SELECT FROM orders", "SELECT * FROM orders JOIN customers ON",
    "SELEC * FROM orders", "SELECT * FROM", "SELECT * FROM orders WHERE", "SELECT SUM(amount FROM orders",
    "SELECT *, FROM orders", "SELECT id FROM orders AS", "SELECT id FROM orders ORDER BY ,id",
    "SELECT * FROM orders JOIN customers USING id", "SELECT COALESCE(id,) FROM orders",
    "SELECT * FROM orders AS (id, amount)", "SELECT * FROM orders JOIN customers USING (1)",
    "SELECT * FROM orders ORDER BY id,",
])
def test_local_syntax_report(servers, sql):
    base = servers["local"]
    request = Request(base + "/api/static-xray/analyze", json.dumps({"sql": sql}).encode(),
                      headers={"Origin": base, "Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
        raw = response.read()
    assert raw == analyze(sql).to_json().encode()
    report = json.loads(raw)
    assert report["status"] == "unsupported" and not report["findings"]
    assert report["statements"][0]["gaps"][0]["category"] in ("malformed_sql", "parser_failure")
