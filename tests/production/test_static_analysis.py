"""Independent expectations for the production Databricks analysis profile."""

from pathlib import Path

import pytest

from tracesql.report import Coverage, Evidence, Status
from tracesql.static import analyze

FIXTURES = Path(__file__).parent / "fixtures"
ENTERPRISE = FIXTURES.parent.parent / "feasibility" / "fixtures" / "static" / "enterprise.sql"


def test_ordinary_query_has_complete_supported_checks_and_no_findings():
    report = analyze((FIXTURES / "ordinary.sql").read_text(encoding="utf-8"))
    [statement] = report.statements
    [edge] = statement.dependencies
    assert report.status == Status.COMPLETED
    assert report.findings == ()
    assert report.coverage["column_references"] == Coverage.COMPLETE
    assert (edge.source_id, edge.target_id, edge.kind, edge.alias) == (
        "s1/root", "relation:ops.orders", "reads_relation", "o",
    )
    assert {item.fragment.sql for item in statement.scopes[0].column_references} == {"o.order_id", "o.amount"}


def test_enterprise_keeps_independent_risks_source_graph_and_correlation():
    report = analyze(ENTERPRISE.read_text(encoding="utf-8"))
    main, independent = report.statements
    assert report.status == Status.INCOMPLETE
    assert main.status == Status.INCOMPLETE
    assert independent.status == Status.COMPLETED
    assert {item.name for item in report.source_relations} == {
        "compliance.eligibility", "compliance.manual_holds", "compliance.site_checks",
        "logistics.parcels", "logistics.scan_events", "reference.reporting_calendar",
        "reference.route_allocations", "reference.service_history", "reference.yard_directory",
    }
    by_id = {scope.id: scope for scope in main.scopes}
    outer = "s1/root/cte[eligible_outcomes]"
    nested = by_id[f"{outer}/subquery[1]"]
    assert nested.parent_id == outer
    assert {
        (ref.fragment.sql, ref.source_scope_id, ref.target_id)
        for ref in nested.column_references if ref.resolution == "correlated_source"
    } == {
        ("o.event_day", outer, "s1/root/cte[parcel_outcomes]"),
        ("o.parcel_id", outer, "s1/root/cte[parcel_outcomes]"),
    }
    assert {("s1/root", "s1/root/derived_table[cards]", "reads_scope"),
            ("s1/root", "s1/root/cte[policy_baseline]", "reads_scope")} <= {
        (edge.source_id, edge.target_id, edge.kind) for edge in main.dependencies
    }
    assert set(by_id["s1/root"].dependency_gap_scope_ids) >= {
        "s1/root/cte[parcel_events]", "s1/root/cte[policy_baseline]",
    }
    assert {
        (finding.rule_id, finding.scope_id, finding.fragment.clause)
        for finding in report.findings
    } == {
        ("outer_join_null_rejection", "s1/root/cte[inspected]", "WHERE"),
        ("join_fanout", "s1/root/cte[labelled_route_units]", "JOIN"),
        ("select_star", "s2/root", "SELECT"),
        ("window_order_ties", "s1/root/cte[scan_candidates]", "OVER"),
    }


def test_incomplete_template_suppresses_dependent_risk_and_keeps_independent_finding():
    report = analyze((FIXTURES / "incomplete.sql").read_text(encoding="utf-8"))
    main, independent = report.statements
    assert (report.status, main.status, independent.status) == (
        Status.INCOMPLETE, Status.INCOMPLETE, Status.COMPLETED,
    )
    assert report.coverage["parse"] == Coverage.COMPLETE
    assert report.coverage["source_relations"] == Coverage.PARTIAL
    assert report.coverage["input_resolution"] == Coverage.PARTIAL
    assert report.coverage["join_fanout"] == Coverage.PARTIAL
    pending = "s1/root/cte[pending]"
    [edge] = [edge for edge in main.dependencies if edge.kind == "unresolved_input"]
    assert edge.source_id == pending and edge.alias == "t"
    scopes = {scope.id: scope for scope in main.scopes}
    assert scopes["s1/root"].dependency_gap_scope_ids == (pending,)
    [gap] = [gap for gap in scopes[pending].gaps if gap.code == "relation_template"]
    assert gap.id == edge.target_id
    assert gap.fragment.sql == "{{ unresolved_orders }}"
    assert [(finding.rule_id, finding.statement_id) for finding in report.findings] == [("select_star", "s2")]


@pytest.mark.parametrize(("predicate", "expected"), [
    ("m.status = 'active'", ["outer_join_null_rejection"]),
    ("m.status = 'active' OR m.status IS NULL", []),
])
def test_null_rejection_and_valid_lookalike(predicate, expected):
    report = analyze(
        "SELECT o.order_id FROM ops.orders o LEFT JOIN ops.members m "
        f"ON o.member_id = m.member_id WHERE {predicate}"
    )
    assert report.status == Status.COMPLETED
    assert [item.rule_id for item in report.findings] == expected
    for item in report.findings:
        assert item.fragment.sql == predicate
        assert item.evidence == Evidence.CONDITIONAL_RISK
        assert item.related_fragments[0].clause == "JOIN"


@pytest.mark.parametrize(("measure", "expected"), [
    ("SUM(o.amount)", ["join_fanout"]),
    ("SUM(DISTINCT o.amount)", []),
    ("SUM(o.amount) OVER (PARTITION BY o.member_id)", []),
])
def test_fanout_and_out_of_profile_lookalikes(measure, expected):
    report = analyze(
        f"SELECT {measure} FROM ops.orders o JOIN ops.members m ON o.member_id = m.member_id"
    )
    assert [item.rule_id for item in report.findings] == expected


def test_script_boundaries_and_independent_parse_recovery():
    report = analyze("SELECT 'a;b'; -- ignored ;\nSELECT FROM; SELECT 1;")
    first, broken, last = report.statements
    assert [item.status for item in (first, broken, last)] == [
        Status.COMPLETED, Status.UNSUPPORTED, Status.COMPLETED,
    ]
    assert first.fragment.sql == "SELECT 'a;b'"
    assert broken.gaps[0].code == "parse_error"
    assert report.status == Status.INCOMPLETE


@pytest.mark.parametrize("sql", [
    "BEGIN SELECT 1; SELECT 2; END;",
    "SELECT (1]; SELECT 2;",
    "SELECT * FROM ${source + 1}",
])
def test_opaque_input_does_not_invent_relations_or_safe_boundaries(sql):
    report = analyze(sql)
    assert report.status == Status.UNSUPPORTED
    assert len(report.statements) == 1
    assert not report.findings and not report.source_relations


def test_unqualified_column_on_unknown_catalog_schema_is_incomplete():
    report = analyze("SELECT order_id FROM ops.orders")
    assert report.status == Status.INCOMPLETE
    assert report.coverage["column_references"] == Coverage.PARTIAL
    assert report.statements[0].scopes[0].gaps[0].code == "unknown_schema"


def test_partially_known_projection_does_not_invent_qualified_columns():
    report = analyze("WITH A AS (SELECT o.amount FROM OPS.Orders O) SELECT Z.other FROM a Z")
    assert report.status == Status.INCOMPLETE
    root = next(scope for scope in report.statements[0].scopes if scope.id == "s1/root")
    assert root.gaps[0].code == "unknown_projected_column"
    assert {item.name for item in report.source_relations} == {"ops.orders"}


def test_delimiter_only_input_is_rejected():
    assert analyze("; ; -- empty").status == Status.REJECTED


def test_mixed_case_template_keeps_its_original_excerpt():
    report = analyze("SELECT t.amount FROM {{ OrderFeed }} t")
    assert report.status == Status.INCOMPLETE
    gaps = report.statements[0].scopes[0].gaps
    assert [(gap.code, gap.fragment.sql) for gap in gaps] == [
        ("relation_template", "{{ OrderFeed }}"), ("unresolved_source_column", "t.amount"),
    ]


def test_opaque_table_function_is_visible_as_unresolved_input():
    report = analyze("SELECT t.x FROM LATERAL explode(array(1)) AS t(x)")
    assert report.status == Status.INCOMPLETE
    assert report.source_relations == ()
    [edge] = report.statements[0].dependencies
    assert (edge.kind, edge.alias) == ("unresolved_input", "t")
    root = next(scope for scope in report.statements[0].scopes if scope.id == "s1/root")
    assert "unsupported_relation" in {gap.code for gap in root.gaps}


def test_value_parameter_marks_input_coverage_without_inventing_a_value():
    report = analyze("SELECT o.amount FROM ops.orders o WHERE o.amount > :min_amount")
    assert report.status == Status.INCOMPLETE
    assert report.coverage["source_relations"] == Coverage.COMPLETE
    assert report.coverage["input_resolution"] == Coverage.PARTIAL
    [gap] = report.statements[0].scopes[0].gaps
    assert (gap.code, gap.fragment.sql) == ("unbound_value", ":min_amount")
