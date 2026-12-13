"""Hand-labelled controls. All names and SQL are synthetic."""
import pytest

from tracesql.static import analyze


def rule_ids(sql, **options):
    return {f.rule_id for f in analyze(sql, **options).findings}


@pytest.mark.parametrize(("expr", "rules"), [
    ("x.k = NULL", {"null_comparison"}), ("NULL <> x.k", {"null_comparison"}),
    ("x.k <=> NULL", set()), ("x.k IS NULL", set()),
    ("x.k NOT IN (1,NULL)", {"not_in_null"}), ("x.k NOT IN (1,2)", set()),
    ("x.k NOT IN (SELECT y.k FROM y)", {"not_in_null"}),
    ("x.k NOT IN (SELECT y.k FROM y WHERE y.k IS NOT NULL)", set()),
    ("x.k NOT IN (SELECT 1 FROM y)", set()),
    ("x.k / 0", {"division_zero"}), ("x.k / x.d", {"division_zero"}),
    ("x.k / 2", set()), ("x.k / NULLIF(x.d, 0)", set()),
    ("x.k / COALESCE(NULLIF(x.d,0),1)", set()),
    ("x.k / COALESCE(x.d,0)", {"division_zero"}),
    ("CASE WHEN x.d=0 THEN NULL ELSE x.k/x.d END", set()),
    ("CASE WHEN x.d<>0 THEN x.k/x.d END", set()),
    ("x.k / CASE WHEN x.d=0 THEN NULL ELSE x.d END", set()),
    ("try_divide(x.k,x.d)", set()),
])
def test_scalar_pairs(expr, rules):
    assert rule_ids(f"SELECT {expr} FROM x") == rules


@pytest.mark.parametrize(("where", "hit"), [
    ("m.k IS NOT NULL", True), ("m.k > o.k AND o.k > 0", True),
    ("m.k IS NULL", False), ("COALESCE(m.k,1) = 1", False),
    ("m.k > 0 OR m.k IS NULL", False), ("o.k > 0", False),
])
def test_outer_pairs(where, hit):
    sql = f"SELECT o.k FROM o LEFT JOIN m ON m.k=o.k AND m.k > 0 WHERE {where}"
    assert ("outer_join_null_rejection" in rule_ids(sql)) == hit


def test_compound_join_measure_and_distinct_control():
    sql = "SELECT SUM(o.n) FROM o JOIN m ON m.k=o.k AND m.r=o.r"
    assert rule_ids(sql) == {"join_fanout"}
    assert not rule_ids(sql.replace("SUM(o.n)", "SUM(DISTINCT o.n)"))


@pytest.mark.parametrize(("group", "declared", "hit"), [
    ("x.k", ["key"], False), ("x.k,x.region", ["key"], True),
    ("x.region", ["region","key"], True),
])
def test_declared_output_grain(group, declared, hit):
    dims = group.replace("x.k", "x.k AS key")
    sql = f"SELECT {dims}, SUM(x.n) AS total FROM x GROUP BY {group}"
    assert ("declared_grain" in rule_ids(sql, expected_grain=declared)) == hit


def test_template_provenance_and_no_synthetic_relation():
    sql = ("\ufeff-- {ignored}\r\nSELECT t.k, '{literal}' AS txt FROM "
           "db_{paramregion}.${paramdbname}.events_{{suffix}} AS t "
           "WHERE t.k > {param} AND t.v = :value; SELECT z.* FROM z")
    report = analyze(sql)
    first, second = report.statements
    assert first.status == "incomplete" and second.status == "completed"
    assert {r.name for r in report.source_relations} == {"z"}
    normalized = sql[1:].replace("\r\n", "\n")
    for item in first.templates:
        frag = item.fragment
        assert normalized[frag.start:frag.end] == frag.sql
    assert {(x.kind, x.fragment.sql) for x in first.templates} == {
        ("identifier", "db_{paramregion}.${paramdbname}.events_{{suffix}}"),
        ("value", "{param}"), ("value", ":value"),
    }
    assert "tracesql_slot" not in report.to_json()


@pytest.mark.parametrize("sql", [
    "SELECT '{{a}}; {b}' AS x -- FROM ${tbl}",
    "SELECT '{literal}' /* {{ignored}} */",
    "SELECT t.`name with { braces }` FROM t",
])
def test_literal_braces(sql):
    report = analyze(sql)
    assert report.status == "completed"
    assert not report.statements[0].templates


def test_malformed_template_preserves_independent_statement():
    report = analyze("SELECT * FROM {param + 1}; SELECT 1")
    assert [s.status for s in report.statements] == ["unsupported", "completed"]
    assert not report.source_relations


def test_scope_identity_and_exact_statement_navigation():
    sql = "-- 📦\nSELECT a.k FROM x a WHERE EXISTS (SELECT 1 FROM y a WHERE a.k=0)"
    report = analyze(sql)
    stmt = report.statements[0]
    assert sql[stmt.fragment.start:stmt.fragment.end] == stmt.fragment.sql
    assert {(s.id, ref.target_id) for s in stmt.scopes for ref in s.column_references} == {
        ("s1/root", "relation:x"), ("s1/root/subquery[1]", "relation:y"),
    }
    assert analyze(sql).to_json() == report.to_json()


def test_partial_binding_retains_literal_semantics():
    sql = "SELECT k = NULL FROM a JOIN b ON a.k=b.k"
    report = analyze(sql)
    assert report.status == "incomplete"
    assert rule_ids(sql) == {"null_comparison"}
    assert report.findings[0].evidence == "structural_fact"


def test_stress_chain_distinct_ids_and_links():
    ctes = ["q0 AS (SELECT t.k FROM t)"]
    for i in range(1, 60):
        ctes.append(f"q{i} AS (SELECT q{i-1}.k FROM q{i-1})")
    sql = "WITH " + ",".join(ctes) + " SELECT q59.k FROM q59"
    report = analyze(sql)
    assert report.status == "completed"
    stmt = report.statements[0]
    assert len(stmt.scopes) == 61
    assert {(e.source_id,e.target_id) for e in stmt.dependencies} >= {
        (f"s1/root/cte[q{i}]", f"s1/root/cte[q{i-1}]") for i in range(1,60)
    }
    assert len(report.to_json().encode()) <= 256*1024


def test_budget_failures():
    for sql, code in [
        ("--" + "é"*16384, "input_byte_limit"),
        ("SELECT 1;"*9, "statement_limit"),
        ("SELECT " + "(" * 33 + "1" + ")" * 33, "nesting_limit"),
        ("SELECT " + ",".join("1" for _ in range(2050)), "token_limit"),
    ]:
        report = analyze(sql)
        assert report.status == "rejected"
        assert report.gaps[0].code == code

@pytest.mark.parametrize(("operation", "kind", "quantifier"), [
    ("UNION", "union", "distinct"), ("UNION ALL", "union", "all"),
    ("EXCEPT", "except", "distinct"), ("EXCEPT ALL", "except", "all"),
])
def test_set_operation_branches(operation, kind, quantifier):
    sql = f"SELECT a.k FROM a {operation} SELECT b.k FROM b"
    stmt = analyze(sql).statements[0]
    scope = next(s for s in stmt.scopes if s.id == "s1/root")
    assert scope.observations == ({"kind": "set_operation", "operator": kind,
                                  "quantifier": quantifier, "branch_projection_widths": [1,1],
                                  "projection_width_status": "equal"},)
    assert {e.target_id for e in stmt.dependencies if e.kind == "uses_set_operand"} == {
        "s1/root/set_operation[1]", "s1/root/set_operation[2]",
    }
    assert not analyze("SELECT a.k FROM a").statements[0].scopes[0].observations


def test_set_projection_mismatch_and_wildcard():
    for right, status in [("b.k,b.v","mismatch"), ("b.*","unknown")]:
        report = analyze("SELECT a.k FROM a UNION SELECT " + right + " FROM b")
        root = report.statements[0].scopes[-1]
        assert root.observations[0]["projection_width_status"] == status
        assert root.rule_states["set_operation"] == "partial"


def test_window_pairs():
    for function, expected in [("row_number", {"window_order_ties"}), ("rank", set()), ("dense_rank", set())]:
        assert rule_ids(f"SELECT {function}() OVER (PARTITION BY x.a ORDER BY x.b) FROM x") == expected


def test_rule_states_report_blocked_partial_unsupported_and_inapplicable():
    root = analyze("SELECT a.n/b.d FROM a JOIN b ON a.k=b.k WHERE k=1").statements[0].scopes[-1]
    assert root.rule_states["division_zero"] == "blocked"
    assert root.rule_states["temporal_join"] == "unsupported"
    assert root.rule_states["window_order_ties"] == "not_applicable"
    root = analyze("SELECT x.n/abs(x.d), x.n/0 FROM x").statements[0].scopes[0]
    assert root.rule_states["division_zero"] == "partial"
    assert root.rule_states["select_star"] == "no_finding"


def test_exact_finding_navigation_and_template_fallback():
    sql = "-- 😀\r\nSELECT t.`A` /* keep */ = NULL FROM t"
    report = analyze(sql)
    [f] = report.findings
    original = sql.replace("\r\n", "\n")
    assert original[f.navigation.start:f.navigation.end] == "t.`A` /* keep */ = NULL"
    assert analyze(sql + " WHERE t.k = {v}").findings[0].navigation == f.navigation
    shifted = "SELECT :param, t.k /* keep */ = NULL FROM t"
    nav = analyze(shifted).findings[0].navigation
    assert shifted[nav.start:nav.end] == "t.k /* keep */ = NULL"
    assert analyze("SELECT :param = NULL").findings[0].navigation is None


def test_opaque_relation_syntax_variants_and_collision():
    for relation in ["${source}", ":db.sales", "db.:name", "`p_{region}`.t", "{{source}}",
                     "warehouse_${paramregion}.orders"]:
        sql = f"SELECT * FROM {relation}; SELECT * FROM tracesql_slot_0x"
        report = analyze(sql)
        first, last = report.statements
        assert first.status == "incomplete" and last.status == "completed"
        assert first.templates[0].fragment.sql == relation
        assert {r.name for r in report.source_relations} == {"tracesql_slot_0x"}


def test_ambiguous_projected_binding_suppresses_join_risk():
    sql = ("WITH a AS (SELECT x.k FROM x), b AS (SELECT y.k FROM y) "
           "SELECT k FROM a LEFT JOIN b ON a.k=b.k WHERE b.k>0")
    root = analyze(sql).statements[0].scopes[-1]
    assert "ambiguous_column" in {g.code for g in root.gaps}
    assert root.rule_states["outer_join_null_rejection"] == "blocked"


def test_report_and_fragment_caps_and_all_graph_limits(monkeypatch):
    from tracesql import static_limits

    report = analyze("SELECT '" + "x"*600 + "'")
    assert report.statements[0].fragment.precision == "source_statement_prefix"
    assert len(report.statements[0].fragment.sql) == 512
    for constant, limit, sql, code in [
        ("AST_NODES", 3, "SELECT a.k FROM a", "ast_node_limit"),
        ("AST_DEPTH", 3, "SELECT a.k+1 FROM a", "ast_depth_limit"),
        ("SCOPES", 1, "WITH a AS (SELECT 1) SELECT * FROM a", "scope_limit"),
        ("EDGES", 1, "SELECT * FROM a JOIN b ON a.k=b.k", "dependency_limit"),
        ("FINDINGS", 1, "SELECT *, 1/0 FROM t", "finding_limit"),
        ("REPORT_BYTES", 8192, "SELECT " + ",".join(f"{i}/0" for i in range(12)), "report_byte_limit"),
    ]:
        with monkeypatch.context() as m:
            m.setattr(static_limits, constant, limit)
            report = analyze(sql)
            assert report.status == "rejected"
            assert report.gaps[0].code == code
            assert not report.findings
            if code == "report_byte_limit":
                assert len(report.to_json().encode()) <= limit


def test_invalid_or_multistatement_grain():
    for invalid in ["key", [], ["a","A"], ["x.k"]]:
        assert analyze("SELECT 1", expected_grain=invalid).gaps[0].code == "invalid_expected_grain"
    assert analyze("SELECT 1; SELECT 2", expected_grain=["k"]).gaps[0].code == "grain_requires_single_statement"


def test_scope_projection_duplicates_are_uncertain():
    report = analyze("WITH a AS (SELECT x.k,x.k FROM x) SELECT a.k FROM a")
    assert "uncertain_projection" in {g.code for g in report.statements[0].scopes[-1].gaps}

def test_grouped_right_keys_leave_match_count_unverified():
    sql = ("WITH m AS (SELECT x.k,COUNT(*) AS n FROM x GROUP BY x.k) "
           "SELECT SUM(o.amount) FROM o JOIN m ON m.k=o.k")
    assert "join_fanout" in rule_ids(sql)
    assert "join_fanout" in rule_ids(sql.replace("GROUP BY x.k", "GROUP BY x.k,x.region"))


def test_right_outer_and_null_preserving_or():
    sql = "SELECT o.k FROM o RIGHT JOIN m ON m.k=o.k WHERE "
    assert rule_ids(sql + "o.k IS NOT NULL") == {"outer_join_null_rejection"}
    assert rule_ids(sql + "o.k>1 OR o.k IS NULL") == set()
    assert rule_ids(sql + "m.k>0") == set()


def test_unsafe_statement_and_redacted_parser_failure(caplog, monkeypatch):
    sql = "ALTER TABLE private_marker ADD CONSTRAINT xyz; SELECT 1"
    assert analyze(sql).statements[0].status == "unsupported"
    assert "private_marker" not in caplog.text

    def fail(*args):
        raise ValueError("private_marker")
    monkeypatch.setattr("tracesql.static.analyze_script", fail)
    report = analyze("SELECT 'private_marker'")
    assert report.status == "failed" and report.gaps[0].code == "analysis_failed"
    assert "private_marker" not in report.to_json() + caplog.text


@pytest.mark.parametrize(("query", "code"), [
    ("SELECT * FROM x; SELECT FROM", "parse_error"),
    ("SELECT 1 FROM a JOIN a AS a ON 1=1", "unsupported_scope"),
    ("SELECT {{projection}} FROM t", "unsupported_template"),
])
def test_statement_gaps_are_machine_readable(query, code):
    assert analyze(query).statements[-1].gaps[0].code == code


def test_qualified_binding_json_path_and_identifier_argument():
    json_path = analyze("SELECT x.payload:field FROM x")
    assert not json_path.statements[0].templates
    stmt = analyze("SELECT * FROM IDENTIFIER(:tbl)").statements[0]
    assert stmt.templates[0].kind == "identifier_argument"
    assert any(g.code == "identifier_parameter" for g in stmt.scopes[0].gaps)


def test_byte_boundary_cli_and_exact_input_limit(tmp_path):
    import subprocess
    import sys
    import json

    valid = "SELECT 1".ljust(32 * 1024)
    assert analyze(valid).status == "completed"
    path = tmp_path / "large.sql"
    path.write_bytes(valid.encode() + b"\xff")
    process = subprocess.run([sys.executable,"-m","tracesql.cli","analyze",str(path),"--json"],
                             capture_output=True)
    assert process.returncode == 2
    assert json.loads(process.stdout)["gaps"][0]["code"] == "input_byte_limit"

def test_temporal_overlap_requires_a_date_typed_shared_point_and_key():
    sql = ("SELECT f.k FROM f JOIN d ON f.k=d.k "
           "AND CAST(f.stamp AS DATE)>=CAST(d.lo AS DATE) "
           "AND CAST(f.stamp AS DATE)<CAST(d.hi AS DATE)")
    assert rule_ids(sql) == {"temporal_join"}
    assert rule_ids(sql.replace("f.k=d.k", "f.k<>d.k")) == set()
    assert rule_ids(sql.replace("f.stamp AS DATE)<", "f.other AS DATE)<")) == set()
    assert rule_ids(sql.replace("AS DATE", "AS INT")) == set()
    assert rule_ids(sql.split(" AND CAST(f.stamp AS DATE)<")[0]) == set()

@pytest.mark.parametrize(("name", "sql"), [
    ("completed", "SELECT s.* FROM demo.yard AS s"),
    ("incomplete", "SELECT t.k FROM db_{paramregion}.events AS t WHERE t.k = NULL"),
    ("rejected", "SELECT 1;" * 9),
])
def test_frontend_exports_match_versioned_serializer(name, sql):
    from pathlib import Path

    folder = Path(__file__).parents[2] / "examples/static/reports"
    assert analyze(sql).to_json() == (folder / f"{name}.json").read_text(encoding="utf-8")


def test_default_graph_and_finding_caps():
    for sql, code in [
        ("WITH " + ",".join(f"q{i} AS (SELECT 1)" for i in range(128)) + " SELECT 1", "scope_limit"),
        ("SELECT 1 FROM t " + " ".join(f"CROSS JOIN t t{i}" for i in range(256)), "dependency_limit"),
        ("SELECT " + ",".join("1/0" for _ in range(129)), "finding_limit"),
        ("SELECT " + "+".join("1" for _ in range(80)), "ast_depth_limit"),
    ]:
        assert analyze(sql).gaps[0].code == code

def test_parser_generated_values_projection_is_not_source_star():
    report = analyze("WITH a AS (VALUES(1)) SELECT * FROM a")
    assert [(f.rule_id,f.scope_id) for f in report.findings] == [("select_star","s1/root")]


def test_singleton_window_and_typed_timestamp_interval():
    assert not rule_ids("SELECT ROW_NUMBER() OVER (ORDER BY 1)")
    assert rule_ids("SELECT f.k FROM f JOIN d ON f.k=d.k "
                    "AND CAST(f.t AS TIMESTAMP)>=CAST(d.a AS TIMESTAMP) "
                    "AND CAST(f.t AS TIMESTAMP)<CAST(d.b AS TIMESTAMP)") == {"temporal_join"}


def test_comma_join_parameter_is_an_opaque_relation():
    report = analyze("SELECT 1 FROM t, :param")
    [item] = report.statements[0].templates
    assert (item.kind, item.fragment.sql) == ("identifier", ":param")
    assert {r.name for r in report.source_relations} == {"t"}
