"""Oracle for the synthetic parcel scorecard, labelled from its SQL before running the demo."""

from pathlib import Path

from tracesql.static import analyze


DEMO = Path(__file__).parents[2] / "examples/static/parcel_scorecard.sql"
CTES = {
    "parcel_events": set(), "scan_candidates": {"parcel_events"},
    "latest_scan": {"scan_candidates"}, "service_rules": set(),
    "parcel_outcomes": {"parcel_events", "latest_scan", "service_rules"},
    "eligible_outcomes": {"parcel_outcomes"}, "inspected": {"parcel_outcomes"},
    "daily_routes": {"eligible_outcomes"}, "allocation_labels": set(),
    "labelled_route_units": {"daily_routes", "allocation_labels"},
    "audit_inputs": set(), "audit_summary": {"audit_inputs"},
    "daily_cards": {"labelled_route_units", "audit_summary"},
    "policy_baseline": set(), "report_cutoff": set(),
}


def test_demo_graph_and_findings():
    sql = DEMO.read_text(encoding="utf-8")
    assert 200 <= len(sql.splitlines()) <= 300
    report = analyze(sql)
    main, other = report.statements
    assert (main.status, other.status) == ("incomplete", "completed")
    root = "s1/root"
    cte = lambda name: f"{root}/cte[{name}]"
    assert {s.id for s in main.scopes if s.kind == "cte"} == {cte(name) for name in CTES}
    for name, parents in CTES.items():
        assert {e.target_id for e in main.dependencies if e.source_id == cte(name)
                and e.kind == "reads_scope"} == {cte(parent) for parent in parents}
    assert {(e.source_id, e.target_id) for e in main.dependencies} >= {
        (cte("audit_inputs")+"/set_operation[1]", cte("inspected")),
        (cte("audit_inputs")+"/set_operation[2]", "relation:compliance.manual_holds"),
        (cte("eligible_outcomes")+"/subquery[1]", cte("parcel_outcomes")),
        (root+"/derived_table[cards]", cte("daily_cards")), (root, root+"/derived_table[cards]"),
        (root, cte("policy_baseline")), (root, cte("report_cutoff")),
    }
    assert {r.name for r in report.source_relations} == {
        "logistics.parcels", "logistics.scan_events", "reference.service_history",
        "compliance.eligibility", "compliance.site_checks", "reference.route_allocations",
        "compliance.manual_holds", "reference.reporting_calendar", "reference.yard_directory",
    }
    assert {(t.kind, t.fragment.sql) for t in main.templates} == {
        ("value", ":period_start"), ("identifier", "policy_{paramregion}.${paramdbname}.{{policy_targets}}"),
    }
    expected = {
        (cte("scan_candidates"), "window_order_ties", "data_dependent"),
        (cte("inspected"), "outer_join_null_rejection", "conditional_risk"),
        (cte("labelled_route_units"), "join_fanout", "conditional_risk"),
        ("s2/root", "select_star", "structural_fact"), ("s2/root", "division_zero", "data_dependent"),
        ("s2/root", "null_comparison", "structural_fact"), ("s2/root", "not_in_null", "structural_fact"),
    }
    assert {(f.scope_id, f.rule_id, f.evidence) for f in report.findings} == expected
    assert len(report.findings) == len(expected)
    by_rule = {f.rule_id: f for f in report.findings}
    assert "NULLIF" not in by_rule["division_zero"].fragment.sql
    assert by_rule["join_fanout"].related_fragments[0].sql == "SUM(d.measured_units)"
    assert next(s for s in main.scopes if s.id == cte("parcel_outcomes")).rule_states["temporal_join"] == "unsupported"
    assert len(main.scopes) == 20 and len(other.scopes) == 1
    assert analyze(sql).to_json() == report.to_json()
