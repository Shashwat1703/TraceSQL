import json
from pathlib import Path
import subprocess
import sys

import pytest

from tracesql.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def run(*args):
    return subprocess.run(
        [sys.executable, "-m", "tracesql.cli", *map(str, args)], capture_output=True, check=False,
    )


@pytest.mark.parametrize(("filename", "status", "exit_code", "finding_count"), [
    ("ordinary.sql", "completed", 0, 0),
    ("incomplete.sql", "incomplete", 3, 1),
    ("missing.sql", "failed", 1, 0),
])
def test_cli_status_and_exit_code(filename, status, exit_code, finding_count):
    result = run("analyze", FIXTURES / filename, "--json")
    report = json.loads(result.stdout)
    assert result.returncode == exit_code
    assert report["status"] == status
    assert len(report["findings"]) == finding_count


def test_conditional_advice_does_not_block_and_json_is_deterministic(tmp_path):
    sql = "SELECT SUM(o.amount)\nFROM ops.orders o JOIN ops.members m ON m.id = o.member_id;"
    first, second = tmp_path / "one.sql", tmp_path / "two.sql"
    first.write_bytes(sql.encode())
    second.write_bytes(("\ufeff" + sql.replace("\n", "\r\n")).encode())
    outputs = [run("analyze", file, "--json") for file in (first, second)]
    assert all(output.returncode == 0 for output in outputs)
    assert outputs[0].stdout == outputs[1].stdout
    assert json.loads(outputs[0].stdout)["findings"][0]["rule_id"] == "join_fanout"


def test_invalid_encoding_and_unsupported_sql(tmp_path):
    file = tmp_path / "input.sql"
    for contents, exit_code, status in [(b"\xff", 2, "rejected"), (b"SET x = 1", 3, "unsupported")]:
        file.write_bytes(contents)
        result = run("analyze", file, "--json")
        assert result.returncode == exit_code
        assert json.loads(result.stdout)["status"] == status


def test_cli_turns_unexpected_analyzer_error_into_failed_report(monkeypatch, capsys):
    def broken(_):
        raise RuntimeError("private diagnostic text")

    monkeypatch.setattr("tracesql.cli.analyze", broken)
    assert main(["analyze", str(FIXTURES / "ordinary.sql"), "--json"]) == 1
    output = capsys.readouterr().out
    assert "private diagnostic text" not in output
    assert json.loads(output)["gaps"][0]["code"] == "analysis_failed"


def test_static_path_does_not_import_execution_or_web():
    process = subprocess.run(
        [sys.executable, "-c",
         "import sys; from tracesql.static import analyze; "
         "assert analyze('SELECT 1').status == 'completed'; "
         "assert not {'duckdb', 'fastapi', 'jinja2'} & sys.modules.keys()"],
        capture_output=True, check=False,
    )
    assert process.returncode == 0, process.stderr
