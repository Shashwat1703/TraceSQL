"""Verify the Git adapter against independently labeled synthetic SQL."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


CHECKER = Path(__file__).resolve().parents[2] / "tools" / "sql_pr_check.py"


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=data, capture_output=True, check=True,
    ).stdout.decode().strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Synthetic fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "untouched.sql").write_text("SELECT * FROM ops.orders;", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def run_check(repo, *, coverage="", rules="", base="HEAD^"):
    return subprocess.run(
        [sys.executable, "-I", str(CHECKER), base, "HEAD"],
        cwd=repo,
        env={**os.environ, "TRACESQL_PR_REQUIRE_COMPLETE": coverage, "TRACESQL_PR_BLOCK_RULES": rules},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_advisory_and_policy(repo):
    (repo / "risk.sql").write_text("SELECT t.id FROM ops.orders t WHERE t.id = NULL;", encoding="utf-8")
    (repo / "clean.SQL").write_text("SELECT t.id FROM ops.orders t WHERE t.id IS NULL;", encoding="utf-8")
    (repo / "partial.sql").write_text(
        "SELECT t.id FROM {{ source_name }} t;\nSELECT i.* FROM ops.independent i;", encoding="utf-8",
    )
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "sql fixture")
    # The committed blob, rather than working tree bytes, is analyzed.
    (repo / "risk.sql").write_text("SELECT 1;", encoding="utf-8")
    result = run_check(repo)
    assert result.returncode == 0, result.stderr
    assert result.stdout == run_check(repo).stdout
    assert "risk.sql" in result.stdout
    assert "clean.SQL — completed, 0 finding(s)" in result.stdout
    assert "partial.sql — incomplete, 1 finding(s)" in result.stdout
    assert result.stdout.count("null_comparison [") == 1
    assert result.stdout.count("select_star [") == 1
    assert "line 2" in result.stdout
    assert "relation_template" in result.stdout
    assert "untouched.sql" not in result.stdout
    assert "Verify:" in result.stdout
    assert run_check(repo, coverage="true").returncode == 1
    assert run_check(repo, rules="select_star").returncode == 1
    assert run_check(repo, rules="join_fanout").returncode == 0
    assert run_check(repo, base="unavailable").returncode == 2


def test_limits_and_git_entry_types(repo):
    (repo / "large.sql").write_bytes(b" " * (32 * 1024 + 1))
    (repo / "invalid.sql").write_bytes(b"\xff")
    (repo / "untouched.sql").unlink()
    git(repo, "add", "-A")
    link_blob = git(repo, "hash-object", "-w", "--stdin", data=b"../untouched.sql")
    git(repo, "update-index", "--add", "--cacheinfo", f"120000,{link_blob},symlink.sql")
    git(repo, "commit", "-qm", "limited fixture")
    result = run_check(repo)
    assert result.returncode == 0, result.stderr
    assert "file exceeds 32768 bytes" in result.stdout
    assert "file is not UTF-8" in result.stdout
    assert "Git entry is not a regular file" in result.stdout
    assert "deleted (no SQL remains to analyze)" in result.stdout
    assert run_check(repo, coverage="true").returncode == 1


def test_file_budget_is_reported(repo):
    for index in range(21):
        (repo / f"query-{index:02}.sql").write_text("SELECT 1;", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "over the SQL file limit")
    result = run_check(repo)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("completed, 0 finding(s)") == 20
    assert "1 SQL file(s) omitted" in result.stdout
    assert run_check(repo, coverage="true").returncode == 1
