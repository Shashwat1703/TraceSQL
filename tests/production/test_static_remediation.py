"""Independent controls for the four T011-F review findings."""
import pytest

from tracesql.static import analyze


@pytest.mark.parametrize(("left", "compound"), [("1", False), ("'1'", False), ("1", True)])
def test_grouping_does_not_certify_join_equality(left, compound):
    sql = (f"WITH l AS (SELECT {left} AS k, 10 AS amount), "
           "v AS (SELECT '01' AS k UNION ALL SELECT '1' AS k), "
           "r AS (SELECT v.k, 10 AS amount FROM v GROUP BY v.k) "
           "SELECT SUM(l.amount) FROM l JOIN r ON l.k=r.k")
    if compound:
        sql += " AND l.amount=r.amount"
    report = analyze(sql)
    assert report.statements[0].scopes[-1].observations[0]["matches_per_row"] == "unverified"
    assert [f.rule_id for f in report.findings] == ["join_fanout"]


@pytest.mark.parametrize("expr", [
    "t.amount / CASE WHEN t.divisor=0 THEN NULL ELSE t.divisor END",
    "CASE WHEN t.divisor<>0 THEN t.amount/t.divisor ELSE NULL END",
    "CASE WHEN t.divisor=0 THEN NULL ELSE t.amount/t.divisor END",
])
def test_case_operand_presence(expr):
    for operand, state in [("", "no_finding"), (" FALSE", "partial")]:
        sql = "SELECT " + expr.replace("CASE", "CASE" + operand) + " FROM transactions t"
        report = analyze(sql)
        assert report.statements[0].scopes[-1].rule_states["division_zero"] == state


@pytest.mark.parametrize(("query", "known"), [
    ("SELECT * FROM customers", False), ("SELECT c.* FROM customers c", False),
    ("SELECT c.k,c.* FROM customers c", False), ("SELECT c.k,c.v FROM customers c", False),
    ("SELECT c.k FROM customers c UNION ALL SELECT d.* FROM d", False),
    ("SELECT c.k FROM customers c", True),
])
def test_alias_list_width(query, known):
    sql = (f"WITH mapping(customer_id) AS ({query}) SELECT 1/m.customer_id "
           "FROM l LEFT JOIN mapping m ON l.k=m.customer_id WHERE m.customer_id>0")
    stmt = analyze(sql).statements[0]
    root = stmt.scopes[-1]
    assert any(e.kind == "reads_scope" and e.alias == "m" for e in stmt.dependencies)
    assert ("uncertain_projection" in {g.code for g in root.gaps}) != known
    assert root.rule_states["outer_join_null_rejection"] == ("finding" if known else "blocked")
    unfiltered = analyze(sql.split(" WHERE ")[0]).statements[0].scopes[-1]
    assert unfiltered.rule_states["division_zero"] == ("finding" if known else "blocked")


@pytest.mark.parametrize(("a", "b", "source", "rule", "hits", "state"), [
    ("1 NOT IN (2)", "(1,2) NOT IN ((1,2))", "", "not_in_null", 0, "partial"),
    ("1 NOT IN (ABS(2))", "(1,2) NOT IN ((1,2))", "", "not_in_null", 0, "partial"),
    ("1 NOT IN (NULL)", "(1,2) NOT IN ((1,2))", "", "not_in_null", 1, "partial"),
    ("1/ABS(2)", "1/t.d", " FROM {{input}} t", "division_zero", 0, "partial"),
    ("1/2", "1/t.d", " FROM {{input}} t", "division_zero", 0, "partial"),
    ("1/0", "1/t.d", " FROM {{input}} t", "division_zero", 1, "partial"),
    ("1/t.a", "1/t.d", " FROM {{input}} t", "division_zero", 0, "blocked"),
    ("(1,2) NOT IN ((1,2))", "(2,3) NOT IN ((3,4))", "", "not_in_null", 0, "unsupported"),
    ("RANK() OVER(ORDER BY t.x)", "ROW_NUMBER() OVER()", " FROM t", "window_order_ties", 0, "partial"),
])
def test_occurrence_order(a, b, source, rule, hits, state):
    for first, second in [(a,b), (b,a)]:
        report = analyze(f"SELECT {first}, {second}{source}")
        assert report.statements[0].scopes[-1].rule_states[rule] == state
        assert sum(f.rule_id == rule for f in report.findings) == hits

@pytest.mark.parametrize("source", [
    "(SELECT c.* FROM customers c) AS m(k)",
    "(SELECT c.k,c.* FROM customers c) AS m(k,extra)",
])
def test_derived_alias_count_cannot_expand_star(source):
    report = analyze(f"SELECT 1/m.k FROM {source}")
    root = report.statements[0].scopes[-1]
    assert any(g.code == "uncertain_projection" for g in root.gaps)
    assert root.rule_states["division_zero"] == "blocked"
