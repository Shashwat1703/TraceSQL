"""Local Plan-stage checks using only approved fixtures and benign canaries."""

from pathlib import Path

import duckdb
import pytest

from release_probe import (
    MAX_DEPTH, MAX_STATEMENTS, MAX_TOKENS, SQL_BYTES,
    Rejected, configure_engine, supervise,
)


ENTERPRISE = Path(__file__).parent / "fixtures" / "static" / "enterprise.sql"
STATIC = {"mode": "static", "sql": "SELECT 1"}


@pytest.mark.parametrize("sql", [
    "SELECT ';(' AS text_value", "CREATE TABLE static_only (id INT)", ENTERPRISE.read_text(encoding="utf-8"),
])
def test_static_worker(tmp_path, sql):
    run = supervise({"mode": "static", "sql": sql}, tmp_path)
    assert run["status"] == "ok"
    assert run["report"]["analysis"]
    assert run["report"]["duckdb_loaded"] is False
    assert run["cleaned"]
    print("static:", {k: v for k, v in run.items() if k not in {"report", "job"}}, "input_bytes", len(sql.encode()))


@pytest.mark.parametrize("sql, expected", [
    ("SELECT " + "é" * SQL_BYTES, "SQL byte limit"),
    ("SELECT 1, '" + "\x01" * 8000 + "'", "encoded request byte limit"),
])
def test_input_caps_before_launch(tmp_path, sql, expected):
    with pytest.raises(Rejected, match=expected) as rejected:
        supervise({"mode": "static", "sql": sql}, tmp_path)
    assert not list(tmp_path.iterdir())
    print("request rejected:", rejected.value)


@pytest.mark.parametrize("sql, expected", [
    ("SELECT 1;" * (MAX_STATEMENTS + 1), "statement limit"),
    ("SELECT " + "(" * (MAX_DEPTH + 1) + "1" + ")" * (MAX_DEPTH + 1), "depth limit"),
    ("SELECT " + "1," * MAX_TOKENS + "1", "token limit"),
    ("SELECT 'unclosed", "tokenization failed"),
    ("SELECT (1]", "unbalanced static delimiters"),
])
def test_static_worker_limits(tmp_path, sql, expected):
    run = supervise({"mode": "static", "sql": sql}, tmp_path)
    assert run["status"] == "rejected" and expected in run["reason"]
    assert run["cleaned"] and not list(tmp_path.iterdir())
    print("static rejected:", run["reason"])


@pytest.mark.parametrize("extra", [
    {"sql": "SELECT 1"}, {"file": "some.csv"}, {"comparator": 99},
    {"variant": "unregistered"}, {"scenario": "unregistered"},
    {"variant": ["full"]},
])
def test_demo_request_allowlist(tmp_path, extra):
    with pytest.raises(Rejected) as rejected:
        supervise({"mode": "scenario", "scenario": "warehouse", "variant": "full"} | extra, tmp_path)
    assert not list(tmp_path.iterdir())
    print("scenario rejected:", rejected.value)


@pytest.mark.parametrize("scenario, variant, expected_net, expected_rows", [
    ("warehouse", "full", "-16.00", 2),
    ("warehouse", "changed", "-5.00", 3),
    ("sales", "full", "-10000.00", 3),
])
def test_live_synthetic_worker(tmp_path, scenario, variant, expected_net, expected_rows):
    run = supervise({"mode": "scenario", "scenario": scenario, "variant": variant}, tmp_path)
    assert run["status"] == "ok"
    assert run["report"]["execution"] == "live synthetic"
    assert run["report"]["net"] == expected_net
    assert run["report"]["output"]["rows"] == expected_rows
    assert run["report"]["baseline_equal"] and run["report"]["groups_reconciled"]
    assert run["cleaned"]
    print("live scenario:", {k: v for k, v in run.items() if k != "job"})


@pytest.mark.parametrize("purpose, expected, budget", [
    ("timeout", "timeout", 2),
    ("crash", "worker_error", 10),
    ("output", "rejected", 10),
])
def test_cleanup_and_recovery(tmp_path, purpose, expected, budget):
    run = supervise(STATIC, tmp_path, timeout=budget, purpose=purpose)
    assert run["status"] == expected
    if purpose == "timeout":
        assert run["canary_started"] and run["exit_code"] != 0
        assert run["wall_ms"] < (budget + 2) * 1000
    if purpose == "output":
        assert run["reason"] == "output byte limit"
    assert run["cleaned"] and not list(tmp_path.iterdir())
    recovery = supervise(STATIC, tmp_path)
    assert recovery["status"] == "ok" and recovery["job"] != run["job"]
    assert recovery["cleaned"] and not list(tmp_path.iterdir())
    print(purpose, {k: v for k, v in run.items() if k != "job"}, "recovery_ms", recovery["wall_ms"])


def test_duckdb_engine_layers(tmp_path):
    canary = tmp_path / "synthetic.csv"
    canary.write_text("id\n1\n", encoding="utf-8")
    with duckdb.connect(":memory:") as db:
        assert db.execute("SELECT * FROM read_csv(?)", [str(canary)]).fetchall() == [(1,)]
    with duckdb.connect(":memory:") as db:
        configure_engine(db)
        flags = db.execute("""SELECT current_setting('enable_external_access'),
            current_setting('autoinstall_known_extensions'), current_setting('autoload_known_extensions'),
            current_setting('allow_community_extensions'), current_setting('lock_configuration'),
            current_setting('threads'), current_setting('memory_limit'), current_setting('temp_directory')""").fetchone()
        assert flags[:6] == (False, False, False, False, True, 1)
        assert flags[7] == ""
        print("engine settings:", flags)
        db.execute("CREATE TABLE trusted AS SELECT 1 AS id")
        assert db.execute("SELECT * FROM trusted").fetchall() == [(1,)]
        destination = (tmp_path / "must_not_write.csv").as_posix().replace("'", "''")
        extension = canary.as_posix().replace("'", "''")
        checks = [
            ("external file read", "SELECT * FROM read_csv(?)", [str(canary)], "file system"),
            ("external file write", f"COPY trusted TO '{destination}'", [], "file system"),
            ("external extension load", f"LOAD '{extension}'", [], "external access|disabled"),
            ("settings change", "SET threads = 2", [], "locked"),
            ("external access re-enable", "SET enable_external_access = true", [], "locked"),
        ]
        for label, sql, params, error in checks:
            with pytest.raises(duckdb.Error, match=error) as denied:
                db.execute(sql, params)
            print("engine denied:", label, type(denied.value).__name__)
        assert not (tmp_path / "must_not_write.csv").exists()
        db.execute("BEGIN TRANSACTION READ ONLY")
        with pytest.raises(duckdb.Error, match="read-only") as denied:
            db.execute("INSERT INTO trusted VALUES (2)")
        print("engine denied: table write", type(denied.value).__name__)
        db.execute("ROLLBACK")
        assert db.execute("SELECT * FROM trusted").fetchall() == [(1,)]
