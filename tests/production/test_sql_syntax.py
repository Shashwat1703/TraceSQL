"""Synthetic SQL goldens. Labels describe the submitted SQL and the two admission policies."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import duckdb
import pytest

from tracesql.csv_native import run_csv_native
from tracesql.diagnose_cli import parse_manifest
from tracesql.generalized import run_csv_generalized, run_generalized
from tracesql.native import run_native
from tracesql.static import analyze
from tracesql.static_limits import REPORT_BYTES


# Static code and relevant source text. None = unknown, '' = insertion, 'statement' = coarse.
# DuckDB labels distinguish original SQL parser/binder behavior from the debugger's allowlist.
BAD = [
    ("SELECT * orders", "wildcard_alias", "orders", "binder"),
    ("SELECT FROM orders", "missing_projection", "", "parser"),
    ("SELECT * FROM orders JOIN customers ON", "missing_join_condition", "ON", "parser"),
    ("SELEC * FROM orders", "parse_error", "statement", "parser"),
    ("SELECT * FROM", "parse_error", "statement", "parser"),
    ("SELECT * FROM orders WHERE", "missing_where_condition", "WHERE", "parser"),
    ("SELECT SUM(amount FROM orders", "unmatched_delimiter", "(", "parser"),
    ("SELECT", "missing_projection", "", "parser"),
    ("SELECT DISTINCT FROM orders", "missing_projection", "", "parser"),
    ("SELECT * AS label FROM orders", "wildcard_alias", "label", "valid"),
    ("SELECT o.* label FROM orders o", "wildcard_alias", "label", "valid"),
    ("SELECT (*) label FROM orders", "wildcard_alias", "label", "valid"),
    ("SELECT * AS (a,b) FROM orders", "wildcard_alias", "statement", "parser"),
    ("SELECT id,,amount FROM orders", "empty_projection_item", ",", "parser"),
    ("SELECT ,id FROM orders", "empty_projection_item", ",", "parser"),
    ("SELECT 1 AS", "missing_alias", "AS", "parser"),
    ("SELECT * FROM orders JOIN customers ON WHERE TRUE", "missing_join_condition", "ON", "parser"),
    ("SELECT 1 FROM (SELECT * FROM orders JOIN customers ON) q", "missing_join_condition", "ON", "parser"),
    ("SELECT * FROM orders JOIN customers USING ()", "empty_join_using", "USING", "parser"),
    ("SELECT COUNT(*) FROM orders HAVING", "missing_having_condition", "HAVING", "parser"),
    ("SELECT COUNT(*) FROM orders GROUP BY", "empty_group_by", "GROUP BY", "parser"),
    ("SELECT 1 +", "parse_error", "statement", "parser"),
    ("SELECT id FROM orders WHERE id =", "parse_error", "statement", "parser"),
    ("SELECT 1 AND", "parse_error", "statement", "parser"),
    ("SELECT SUM() FROM orders", "parse_error", "statement", "binder"),
    ("SELECT IF(,1,2)", "empty_function_argument", ",", "parser"),
    ("SELECT COALESCE(1,,2)", "empty_function_argument", ",", "parser"),
    ("WITH q AS () SELECT * FROM q", "parse_error", "statement", "parser"),
    ("WITH q AS (42) SELECT * FROM q", "scalar_cte_body", "statement", "parser"),
    ("WITH q AS (1 + 2) SELECT * FROM q", "scalar_cte_body", "statement", "parser"),
    ("WITH q AS (COUNT(1)) SELECT * FROM q", "scalar_cte_body", "statement", "parser"),
    ("WITH q AS (SELECT FROM orders) SELECT * FROM q", "missing_projection", "", "parser"),
    ("SELECT (1]", "unmatched_delimiter", "]", "parser"),
    ("SELECT 'unterminated", "token_error", None, "parser"),
    ("SELECT 1 UNION ALL", "parse_error", "statement", "parser"),
    ("SELECT 1 INTERSECT SELECT", "missing_projection", "", "parser"),
    ("SELECT DISTINCT", "missing_projection", "", "parser"),
    ("SELECT id FROM orders WHERE id IN (SELECT FROM customers)", "missing_projection", "", "parser"),
]

# Number of projection-star findings. The last column allows known catalog/template coverage gaps.
GOOD = [
    ("SELECT 1 AS test_value;", 0, "completed"),
    ("SELECT 100 total_sales;", 0, "completed"),
    ("SELECT * FROM orders;", 1, "completed"),
    ("SELECT COUNT(*) FROM orders;", 0, "completed"),
    ("SELECT 2 * 3 AS amount", 0, "completed"),
    ("SELECT o.* FROM orders o", 1, "completed"),
    ("SELECT COUNT(*) n FROM orders", 0, "completed"),
    ("SELECT 1 WHERE TRUE", 0, "completed"),
    ("SELECT o.id FROM orders o INNER JOIN customers c ON o.id = c.id", 0, "completed"),
    ("SELECT * FROM orders LEFT JOIN customers ON TRUE", 1, "completed"),
    ("SELECT * FROM orders CROSS JOIN customers", 1, "completed"),
    ("SELECT * FROM orders JOIN customers", 1, "completed"),  # Databricks optional criteria
    ("SELECT * FROM orders JOIN customers USING (id)", 1, "completed"),
    ("SELECT * FROM orders NATURAL JOIN customers", 1, "completed"),
    ("WITH a AS (SELECT 1 AS id), b AS (SELECT a.id FROM a) SELECT b.id FROM b", 0, "completed"),
    ("SELECT q.id FROM (SELECT 1 AS id) q", 0, "completed"),
    ("SELECT 'WHERE ON ; SELECT FROM' AS text", 0, "completed"),
    ("SELECT 1 /* JOIN t ON */ AS `SELECT`", 0, "completed"),
    ("SELECT 1 AS `ON` -- HAVING", 0, "completed"),
    ("SELECT * FROM orders JOIN customers ON /* predicate */ FALSE", 1, "completed"),
    ("SELECT * FROM orders WHERE EXISTS (SELECT 1)", 1, "completed"),
    ("SELECT COUNT(*) FROM orders HAVING TRUE", 0, "completed"),
    ("SELECT 1 GROUP BY ALL", 0, "completed"),
    ("SELECT * EXCEPT (amount) FROM orders", 1, "incomplete"),  # Databricks star exclusion
    ("SELECT 1 WHERE 1 = :period", 0, "incomplete"),
    ("SELECT * FROM policy_${region}.orders", 1, "incomplete"),
    ("SELECT 1 UNION ALL SELECT 2", 0, "completed"),
    ("WITH t AS (VALUES (1), (2)) SELECT * FROM t", 1, "incomplete"),  # unmodeled VALUES relation
    ("SELECT COALESCE(NULL, 1)", 0, "completed"),
    ("SELECT IF(TRUE, 1, 2)", 0, "completed"),
]


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    directory = tmp_path_factory.mktemp("syntax")
    manifest = {"sources": [], "snapshot_id": "syntax", "population": "One synthetic row per input"}
    for name in ("orders", "customers"):
        path = directory / (name + ".csv")
        path.write_bytes(b"id,amount\nA,2.00\n")
        manifest["sources"].append({
            "relation": name, "path": path.name, "null_marker": "NULL",
            "columns": [{"name": "id", "type": "VARCHAR"}, {"name": "amount", "type": "DECIMAL(10,2)"}],
        })
    file = directory / "manifest.json"
    file.write_text(json.dumps(manifest), encoding="utf-8")
    data, *_ = parse_manifest(manifest, directory)
    assert data.validation.outcome == "accepted" and data.snapshot
    return data, file


@pytest.fixture(scope="module")
def reference():
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as connection:
        for name in ("orders", "customers"):
            connection.execute(f"CREATE TABLE {name} AS SELECT 'A' id, 2.00 amount")
        yield connection


def forbid_execution(*args, **kwargs):
    pytest.fail("Malformed or ineligible SQL reached the execution boundary.")


def debugger_reports(sql, data):
    return (
        run_native(sql, data.snapshot, "id"), run_csv_native(sql, data, "id"),
        run_generalized(sql, data.snapshot), run_csv_generalized(sql, data),
    )


@pytest.mark.parametrize(("sql", "code", "excerpt", "duck_outcome"), BAD)
def test_malformed_entry_points(sql, code, excerpt, duck_outcome, inputs, reference, monkeypatch):
    # Independent engine sees the exact original SQL on a fixture with both referenced relations.
    if duck_outcome == "valid":
        assert reference.execute(sql).fetchall() == [("A", 2)]
    else:
        exception = duckdb.ParserException if duck_outcome == "parser" else duckdb.BinderException
        with pytest.raises(exception):
            reference.execute(sql)
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    report = analyze(sql)
    assert report.status == "unsupported"
    assert not report.findings and not report.source_relations
    for stmt in report.statements:
        assert not stmt.scopes and not stmt.dependencies and stmt.coverage["scope_graph"] == "not_assessed"
    gaps = report.statements[0].gaps if report.statements else report.gaps
    gap, = gaps
    assert gap.diagnostic_code == code and gap.guidance and gap.detail
    assert gap.statement_id == ("s1" if report.statements else None)
    assert gap.category == ("parser_failure" if code in ("parse_error", "token_error") else "malformed_sql")
    if excerpt is None:
        assert gap.fragment is None
    else:
        loc = gap.fragment
        assert loc.sql == sql[loc.start:loc.end] == (sql if excerpt == "statement" else excerpt)
        assert loc.precision == ("statement" if excerpt == "statement" else
                                 "insertion_boundary" if excerpt == "" else "exact_token")
    assert report.to_json() == analyze(sql).to_json()
    assert len(report.to_json().encode()) <= REPORT_BYTES
    for i, native in enumerate(debugger_reports(sql, inputs[0])):
        assert native.status == "unsupported" and native.coverage["execution"] == "not_assessed"
        gap, = native.gaps
        if code == "wildcard_alias":  # Legal DuckDB alias syntax, ineligible debugger projection.
            assert not hasattr(gap, "category")
            assert native.coverage["parse"] == "complete"
        else:
            expected = "parser_failure" if code in ("parse_error", "token_error", "unmatched_delimiter") else "malformed_sql"
            assert gap.category == expected and native.coverage["parse"] == "unsupported"
            if expected == "malformed_sql":
                assert gap.diagnostic_code == code and gap.statement_id == "s1"
            else:
                assert gap.code == ("unsupported_native_query" if i < 2 else "parse_failed")


@pytest.mark.parametrize(("sql", "stars", "status"), GOOD)
def test_valid_databricks_controls(sql, stars, status):
    report = analyze(sql)
    assert report.status == status
    assert [f.rule_id for f in report.findings] == ["select_star"] * stars
    assert not any(hasattr(g, "category") for s in report.statements for g in s.gaps)
    if "VALUES" in sql:
        assert any(g.code == "unsupported_relation" for s in report.statements for scope in s.scopes for g in scope.gaps)


@pytest.mark.parametrize(("sql", "rows", "eligible"), [
    ("SELECT id AS original FROM orders", [("A",)], True),
    ("FROM orders SELECT id", [("A",)], True),  # DuckDB FROM-first
    ("SELECT original: id FROM orders", [("A",)], True),  # DuckDB prefix alias
    ("SELECT id, FROM orders", [("A",)], True),  # DuckDB trailing comma
    ("SELECT * EXCLUDE (amount) FROM orders", [("A",)], False),
    ("SELECT o.* AS label FROM orders o", [("A", 2)], False),
    ("SELECT * FROM orders POSITIONAL JOIN customers", [("A", 2, "A", 2)], False),
])
def test_valid_duckdb_controls(sql, rows, eligible, inputs, reference):
    assert reference.execute(sql).fetchall() == rows
    for report in debugger_reports(sql, inputs[0]):
        assert report.status == ("completed" if eligible else "unsupported")
        assert all(not hasattr(g, "category") for g in report.gaps)
        if eligible:
            result = report.native.baseline if report.mode == "native" else report.baseline
            assert list(result.rows) == rows


@pytest.mark.parametrize("bad_index", [0, 1, 2])
def test_locations_in_long_repeated_script(bad_index):
    # Repeat both the source token and comment text. Apply two unequal-width substitutions.
    prefix = "/* " + "long script \U0001f4e6 ON " * 70 + "*/\n"
    valid = "SELECT * FROM orders JOIN customers ON TRUE"
    bad = "SELECT :p FROM db_${region}.orders JOIN customers ON"
    statements = [prefix + (bad if i == bad_index else valid) for i in range(3)]
    sql = ";\n".join(statements)
    report = analyze("\ufeff" + sql.replace("\n", "\r\n"))
    assert report.status == "incomplete"
    assert [f.statement_id for f in report.findings] == [f"s{i+1}" for i in range(3) if i != bad_index]
    stmt = report.statements[bad_index]
    gap, = stmt.gaps
    assert not stmt.scopes and gap.statement_id == stmt.id and gap.fragment.sql == "ON"
    end = len(";\n".join(statements[:bad_index + 1]))
    loc = gap.fragment
    assert (loc.start, loc.end, loc.precision) == (end - 2, end, "exact_token")
    assert (loc.line, loc.column, loc.end_line, loc.end_column) == (2*bad_index+2, len(bad)-1, 2*bad_index+2, len(bad)+1)
    assert len(sql[:loc.start].encode("utf-16-le")) // 2 > loc.start
    assert report.provenance.input_sha256 == sha256(sql.encode()).hexdigest()


def test_repeated_invalid_statements_and_missing_boundary():
    sql = "SELECT FROM orders; SELECT * FROM orders; SELECT FROM orders"
    report = analyze(sql)
    assert report.status == "incomplete" and len(report.findings) == 1
    for index, start in ((0, 0), (2, sql.rindex("SELECT"))):
        gap, = report.statements[index].gaps
        assert gap.statement_id == f"s{index + 1}"
        assert gap.fragment.start == gap.fragment.end == start + len("SELECT")
    broken = analyze("SELECT * FROM orders; SELECT (1; SELECT * FROM customers")
    assert len(broken.statements) == 2 and [f.statement_id for f in broken.findings] == ["s1"]
    assert broken.statements[-1].coverage["statement_boundaries"] == "unsupported"
    assert analyze("SELECT * FROM orders JOIN customers ON {{condition}}").statements[0].gaps[0].code == "unsupported_template"


def test_statement_only_unknown_and_opaque_cte_locations():
    # The verified statement exceeds the excerpt budget. A prefix could miss the error.
    long_sql = "SELECT 1 " + "/* padding */ " * 50 + "+"
    gap, = analyze(long_sql).statements[0].gaps
    assert gap.category == "parser_failure" and gap.fragment is None
    stmt, = analyze("WITH q AS (TABLE orders) SELECT * FROM q").statements
    assert stmt.status == "unsupported" and not stmt.scopes
    assert stmt.gaps[0].code == "unsupported_scope" and not hasattr(stmt.gaps[0], "category")


def test_native_offsets_and_single_statement_boundary(inputs, monkeypatch):
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    sql = "/* \U0001f4e6 */ SELECT id FROM orders\r\nWHERE"
    for report in debugger_reports(sql, inputs[0]):
        loc = report.gaps[0].fragment
        assert sql[loc.start:loc.end] == loc.sql == "WHERE"
        assert (loc.line, loc.column, loc.end_line, loc.end_column) == (2, 1, 2, 6)
    for report in debugger_reports("SELECT id FROM orders; SELECT FROM customers", inputs[0]):
        assert report.status == "unsupported" and report.gaps[0].statement_id is None


@pytest.mark.parametrize("index", [0, 1])
def test_independent_parcel_statements(index):
    sql = (Path(__file__).parents[2] / "examples/static/parcel_scorecard.sql").read_text(encoding="utf-8")
    good = analyze(sql)
    # Mutate the first real SELECT in the main CTE or in the independent second statement.
    start = good.statements[index].fragment.start
    at = sql.index("SELECT", start)
    broken = analyze(sql[:at] + "SELECT FROM orders UNION " + sql[at:])
    assert broken.status == "incomplete" and broken.statements[index].status == "unsupported"
    assert not broken.statements[index].scopes and not broken.statements[index].dependencies
    remaining = [f.id for f in good.findings if f.statement_id != f"s{index+1}"]
    assert [f.id for f in broken.findings] == remaining and len(remaining) == (4, 3)[index]


@pytest.mark.parametrize("sql", [case[0] for case in BAD[:7]])
def test_owner_cases_through_both_clis(sql, inputs, tmp_path):
    path = tmp_path / "submitted.sql"
    path.write_text(sql, encoding="utf-8")
    for args, expected in (
        (["analyze", str(path), "--json"], analyze(sql)),
        (["diagnose", str(path), "--manifest", str(inputs[1])], run_csv_generalized(sql, inputs[0])),
    ):
        run = subprocess.run([sys.executable, "-m", "tracesql.cli", *args], capture_output=True, timeout=20)
        assert run.returncode == 3 and not run.stderr
        assert run.stdout.decode("utf-8") == expected.to_json()

# Independent review ledger plus the reported wildcard and grouped execution variants.
@pytest.mark.parametrize(("sql", "code", "anchor"), [
    ("SELECT *, FROM orders", "trailing_projection_comma", ","),
    ("SELECT id, FROM orders", "trailing_projection_comma", ","),
    ("SELECT q.id FROM (SELECT id, FROM orders) q", "trailing_projection_comma", ","),
    ("SELECT * FROM orders AS", "missing_table_alias", "AS"),
    ("SELECT id FROM orders AS", "missing_table_alias", "AS"),
    ("SELECT * FROM (SELECT 1) AS", "missing_table_alias", "AS"),
    ("SELECT * FROM orders JOIN customers /* x */ AS", "missing_table_alias", "AS"),
    ("SELECT id FROM orders GROUP BY ,id", "empty_group_item", ","),
    ("SELECT id FROM orders ORDER BY id,,amount", "empty_order_item", ","),
    ("SELECT id FROM orders GROUP BY GROUPING SETS (, (id))", "empty_group_item", ","),
    ("SELECT id, SUM(amount) AS total FROM orders GROUP BY ,id", "empty_group_item", ","),
    ("SELECT id, SUM(amount) AS total FROM orders GROUP BY id ORDER BY ,id", "empty_order_item", ","),
    ("SELECT o.id FROM orders o JOIN customers c USING (,id)", "empty_using_item", ","),
    ("SELECT o.id FROM orders o JOIN customers c USING (id,,amount)", "empty_using_item", ","),
    ("SELECT * FROM orders JOIN customers USING (id,,amount)", "empty_using_item", ","),
    ("SELECT * FROM orders JOIN customers USING id", "using_parentheses", "USING"),
    ("SELECT COALESCE(id,) FROM orders", "trailing_function_comma", ","),
    ("SELECT *, COALESCE(o.id,) FROM orders o", "trailing_function_comma", ","),
])
def test_independent_review(sql, code, anchor, inputs, reference, monkeypatch):
    report = analyze(sql)
    stmt, = report.statements
    gap, = stmt.gaps
    assert report.status == "unsupported" and not (stmt.scopes or report.source_relations or report.findings)
    assert (gap.category, gap.diagnostic_code, gap.statement_id) == ("malformed_sql", code, "s1")
    start = sql.rindex(anchor)
    assert (gap.fragment.start, gap.fragment.end, gap.fragment.sql) == (start, start + len(anchor), anchor)
    if code.startswith("trailing_"):
        assert reference.execute(sql).fetchall()
        return
    with pytest.raises(duckdb.ParserException):
        reference.execute(sql)
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    for result in debugger_reports(sql, inputs[0]):
        assert result.status == "unsupported" and result.gaps[0].diagnostic_code == code


@pytest.mark.parametrize("sql", [
    "SELECT o.* EXCEPT (amount) FROM orders AS o",
    "SELECT CAST(id AS STRING) FROM orders o",
    "SELECT id, SUM(amount) FROM orders GROUP BY 1 ORDER BY 1 DESC NULLS LAST",
    "SELECT COUNT(*) FROM orders GROUP BY GROUPING SETS ((), (id))",
    "SELECT ROW_NUMBER() OVER (ORDER BY id, amount DESC) FROM orders",
    "SELECT * FROM orders JOIN customers USING (/*comma,*/ `id`, amount)",
    "SELECT COALESCE(NULL, CONCAT('a,)', 'b'))",
    "SELECT named_struct('x', 1) AS `AS`",
    "SELECT my_func(a => 1, b => 2)",
])
def test_review_valid_controls(sql):
    assert analyze(sql).status in ("completed", "incomplete")


def test_review_location_after_substitution():
    sql = "\ufeffSELECT * FROM orders;\r\n/* \U0001f4e6 */ SELECT :p FROM db_${region}.orders AS"
    report = analyze(sql)
    gap, = report.statements[1].gaps
    line = sql.split("\r\n")[1]
    normalized = sql[1:].replace("\r\n", "\n")
    assert gap.statement_id == "s2" and [f.statement_id for f in report.findings] == ["s1"]
    loc = gap.fragment
    assert (loc.sql, loc.start, loc.end) == ("AS", len(normalized)-2, len(normalized))
    assert (loc.line, loc.column, loc.end_line, loc.end_column) == (2, len(line)-1, 2, len(line)+1)

@pytest.mark.parametrize(("sql", "eligible"), [
    ("SELECT id, FROM orders", True),
    ("SELECT id FROM orders AS o", True),
    ("SELECT id, SUM(amount) AS total FROM orders GROUP BY id", True),
    ("SELECT o.id FROM orders o JOIN customers c USING (id,)", False),
    ("SELECT COALESCE(id,) FROM orders", False),
])
def test_review_duckdb_controls(sql, eligible, inputs, reference):
    rows = reference.execute(sql).fetchall()
    assert rows
    for report in debugger_reports(sql, inputs[0]):
        assert report.status == ("completed" if eligible else "unsupported")
        assert all(not hasattr(g, "category") for g in report.gaps)
        if eligible:
            baseline = report.native.baseline if report.mode == "native" else report.baseline
            assert list(baseline.rows) == rows


@pytest.mark.parametrize(("sql", "code", "token"), [
    ("SELECT * FROM orders AS (id, amount)", "missing_table_alias", "AS"),
    ("SELECT * FROM (SELECT 1) AS (col)", "missing_table_alias", "AS"),
    ("SELECT * FROM orders AS 123", "missing_table_alias", "123"),
    ("SELECT * FROM orders o JOIN customers c USING (1)", "invalid_using_item", "1"),
    ("SELECT * FROM orders o JOIN customers c USING (o.id)", "invalid_using_item", "."),
    ("SELECT * FROM orders JOIN customers USING (id, abs(amount))", "invalid_using_item", "("),
    ("SELECT * FROM orders JOIN customers USING (id + amount)", "invalid_using_item", "+"),
    ("SELECT * FROM orders JOIN customers USING ((id))", "invalid_using_item", "("),
])
def test_f2_relation_names(sql, code, token, inputs, reference, monkeypatch):
    with pytest.raises(duckdb.ParserException):
        reference.execute(sql)
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    static = analyze(sql)
    stmt, = static.statements
    assert not (static.findings or stmt.scopes or stmt.dependencies or static.source_relations)
    for report in (static, *debugger_reports(sql, inputs[0])):
        gap, = stmt.gaps if report is static else report.gaps
        assert report.status == "unsupported" and gap.statement_id == "s1"
        assert (gap.category, gap.diagnostic_code) == ("malformed_sql", code)
        assert gap.fragment.sql == token == sql[gap.fragment.start:gap.fragment.end]


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders GROUP BY id, amount,",
    "SELECT * FROM orders ORDER BY id,",
    "SELECT COUNT(*) FROM orders GROUP BY GROUPING SETS ((id),)",
    "SELECT COUNT(*) FROM orders GROUP BY GROUPING SETS ((), (id,))",
    "SELECT ROW_NUMBER() OVER (ORDER BY id DESC,) FROM orders",
    "SELECT id FROM orders GROUP BY id, ORDER BY 1",
    "SELECT COUNT(*) FROM orders GROUP BY ROLLUP(id,)",
    "SELECT COUNT(*) FROM orders GROUP BY CUBE(id,)",
])
def test_f2_clause_separator(sql, reference):
    report = analyze(sql)
    stmt, = report.statements
    gap, = stmt.gaps
    assert report.status == "unsupported" and not (report.findings or stmt.scopes)
    assert gap.diagnostic_code in ("empty_group_item", "empty_order_item")
    assert gap.fragment.start == sql.rindex(",") and gap.fragment.sql == ","
    if sql in ("SELECT * FROM orders GROUP BY id, amount,", "SELECT * FROM orders ORDER BY id,",
               "SELECT COUNT(*) FROM orders GROUP BY GROUPING SETS ((id),)"):
        start = gap.fragment.start
        assert reference.execute(sql).fetchall() == reference.execute(sql[:start] + sql[start + 1:]).fetchall()


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders AS o(id, amount)",
    "SELECT * FROM orders o(id, amount)",
    "SELECT * FROM (SELECT 1) AS `where`(col)",
    "WITH q(col) AS (SELECT 1) SELECT * FROM q",
    "SELECT * FROM range(2) AS r(col)",
    "SELECT CAST(1 AS STRING) AS name",
    "SELECT * FROM orders JOIN customers USING (/* , */ `id`, amount)",
    "SELECT count(*) FROM orders GROUP BY GROUPING SETS ((), (id, amount))",
    "SELECT count(*) FROM orders GROUP BY ROLLUP(id, amount), CUBE(amount)",
    "SELECT ROW_NUMBER() OVER (ORDER BY COALESCE(amount, 0) DESC NULLS LAST) FROM orders",
])
def test_f2_valid_controls(sql):
    assert analyze(sql).status in ("completed", "incomplete")


def test_f2_mapped_using_and_independent_statement():
    second = "/* \U0001f4e6 */ SELECT :p FROM db_${region}.orders o JOIN customers c USING (`o`.id)"
    report = analyze("\ufeffSELECT * FROM orders;\r\n" + second)
    stmt = report.statements[1]
    gap, = stmt.gaps
    assert [f.statement_id for f in report.findings] == ["s1"]
    assert gap.statement_id == "s2" and gap.diagnostic_code == "invalid_using_item"
    loc = gap.fragment
    assert (loc.line, loc.column, loc.end_column, loc.sql) == (2, second.rindex(".")+1, second.rindex(".")+2, ".")
    assert loc.start == len("SELECT * FROM orders;\n") + second.rindex(".")


def test_f2_duckdb_quoted_using_names(inputs, reference, monkeypatch):
    sql = """SELECT * FROM orders JOIN customers USING ("id", /* separator */ 'amount',)"""
    assert reference.execute(sql).fetchall() == [("A", 2)]
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    for report in debugger_reports(sql, inputs[0]):
        assert report.status == "unsupported" and report.coverage["parse"] == "complete"
        assert all(not hasattr(gap, "category") for gap in report.gaps)


def test_r3_duckdb_alias_inventory(reference):
    from tracesql.syntax import DiagnosticDuckDBParser

    reserved = set()
    for word, in reference.execute("SELECT keyword_name FROM duckdb_keywords()").fetchall():
        try:
            reference.extract_statements(f"SELECT id FROM orders AS {word}")
        except duckdb.ParserException:
            reserved.add(word)
    assert reserved == DiagnosticDuckDBParser.reserved_table_aliases


@pytest.mark.parametrize("alias,category", [("WHERE", "malformed_sql"), ("LaTeRaL", "malformed_sql"),
                                            ("`where`", "parser_failure")])
def test_r3_debugger_alias_boundary(alias, category, inputs, reference, monkeypatch):
    sql = f'SELECT id FROM orders AS {alias}'
    if category == "parser_failure":
        sql = 'SELECT "where".id FROM orders AS ' + alias
        assert reference.execute(sql).fetchall() == [("A",)]
    else:
        with pytest.raises(duckdb.ParserException):
            reference.execute(sql)
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    for report in debugger_reports(sql, inputs[0]):
        gap, = report.gaps
        assert report.status == "unsupported" and gap.category == category
        if category == "malformed_sql":
            assert gap.diagnostic_code == "reserved_table_alias"
            assert (gap.fragment.start, gap.fragment.end, gap.fragment.sql) == (sql.rindex(alias), len(sql), alias)


@pytest.mark.parametrize("alias", ['"WHERE"', "'WHERE'", 'columns', 'current_user'])
def test_r3_admitted_alias(alias, inputs, reference):
    sql = f"SELECT id FROM orders AS {alias}"
    assert reference.execute(sql).fetchall() == [("A",)]
    for report in debugger_reports(sql, inputs[0]):
        assert report.status == "completed"
        assert list((report.native.baseline if report.mode == "native" else report.baseline).rows) == [("A",)]


@pytest.mark.parametrize("group,shared", [
    ("id, WITH ROLLUP", False), ("id, /* suffix */ WITH CUBE", False),
    ("ROLLUP(id,,amount)", True), ("CUBE(,amount)", True),
    ("GROUPING SETS ((id,,amount))", True), ("GROUPING SETS ((,id), ())", True),
])
def test_r3_missing_group_item(group, shared, inputs, reference, monkeypatch):
    sql = "SELECT COUNT(*) FROM orders GROUP BY " + group
    r = analyze(sql)
    s, = r.statements
    g, = s.gaps
    anchor = sql.index(",,")+1 if ",," in sql else sql.index(",")
    assert (r.status, g.diagnostic_code, g.fragment.start, g.fragment.end) == ("unsupported", "empty_group_item", anchor, anchor+1)
    assert not (r.findings or r.source_relations or s.scopes)
    if shared:
        with pytest.raises(duckdb.ParserException):
            reference.execute(sql)
        monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
        monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
        for report in debugger_reports(sql, inputs[0]):
            assert report.gaps[0].diagnostic_code == "empty_group_item"


@pytest.mark.parametrize("tail", ["AS `ANTI`", "AS where", "GROUP BY id WITH ROLLUP", "GROUP BY id WITH CUBE",
                                  "GROUP BY GROUPING SETS ((id,amount),())", "GROUP BY ROLLUP(COALESCE(id, ',,'),amount)"])
def test_r3_static_controls(tail):
    assert analyze("SELECT * FROM orders " + tail).status in ("completed", "incomplete")


def test_r3_static_dialect_location():
    sql = "\ufeffSELECT * FROM orders;\r\n/* \U0001f4e6 */ SELECT :p FROM db_${region}.orders AS ANTI"
    report = analyze(sql)
    gap, = report.statements[1].gaps
    assert gap.category == "malformed_sql" and gap.statement_id == "s2"
    assert gap.diagnostic_code == "reserved_table_alias" and gap.fragment.sql == "ANTI"
    assert (gap.fragment.start, gap.fragment.end) == (len(sql)-6, len(sql)-2)
    assert [f.statement_id for f in report.findings] == ["s1"]


def test_r3_implicit_alias_and_cte_context(inputs, monkeypatch):
    sql = "SELECT id FROM orders binary"
    monkeypatch.setattr("tracesql.native.duckdb.connect", forbid_execution)
    monkeypatch.setattr("tracesql.generalized.execute", forbid_execution)
    for report in debugger_reports(sql, inputs[0]):
        assert report.gaps[0].diagnostic_code == "reserved_table_alias"
    assert analyze("SELECT * FROM orders MASK").statements[0].gaps[0].diagnostic_code == "reserved_table_alias"
    assert analyze("WITH mask AS (SELECT 1) SELECT * FROM mask").status == "completed"
    assert analyze("SELECT * FROM orders AS 'ANTI'").statements[0].gaps[0].category == "parser_failure"
