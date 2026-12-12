"""Independently labelled oracle for T009-A, written before analyzer execution."""

import hashlib
import json
from pathlib import Path

import pytest

from static_probe import analyze


FIXTURES = Path(__file__).parent / "fixtures" / "static"
ANCHOR_PATHS = {
    "root": {"a": ("scope", "root/cte[a]"), "active": ("scope", "root/derived[active]")},
    "root/derived[active]": {"m": ("scope", "root/derived[active]/cte[a]")},
}
ANCHOR_SCHEMA = json.loads((FIXTURES / "anchor-schema.json").read_text(encoding="utf-8"))


def read_fixture(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def assert_source(scope, alias, kind, target):
    assert scope["sources"][alias] == {"kind": kind, "target": target}


def assert_finding(statement, rule_id, scope, fragment, evidence):
    matches = [
        finding for finding in statement["findings"]
        if (finding["rule"], finding["scope"], finding["evidence"])
        == (rule_id, scope, evidence)
    ]
    assert len(matches) == 1
    finding = matches[0]
    assert fragment.casefold() in " ".join(finding["fragment"].split()).casefold()
    assert finding["severity"] and finding["confidence"]
    assert finding["verify"] and finding["consequence"]
    assert finding["location"] == "statement and scope"


@pytest.mark.parametrize("filename", ["anchor.sql", "long_chain.sql"])
def test_anchor_and_long_chain(filename):
    sql = read_fixture(filename)
    if filename == "long_chain.sql":
        assert 200 <= len(sql.splitlines()) <= 300
        sql = sql.replace("\r\n", "\n").replace("\n", "\r\n")
        assert "\r\n" in sql
    main, opaque, independent = analyze(sql, schema=ANCHOR_SCHEMA)["statements"]
    assert main["status"] == "partial"
    assert main["physical_sources"] == ["ops.events", "ops.members", "ops.orders"]
    for path, bindings in ANCHOR_PATHS.items():
        for alias, (kind, target) in bindings.items():
            assert_source(main["scopes"][path], alias, kind, target)
    derived = "root/derived[active]"
    assert_source(main["scopes"][f"{derived}/cte[a]"], "members", "relation", "ops.members")
    correlated = main["scopes"][f"{derived}/subquery[1]"]
    assert_source(correlated, "e", "relation", "ops.events")
    assert correlated["correlated"] == {"m.customer_id": f"{derived}/cte[a]"}
    if filename == "long_chain.sql":
        for index in range(1, 44):
            current = f"root/cte[order_stage_{index:02}]"
            prior = "order_seed" if index == 1 else f"order_stage_{index - 1:02}"
            assert_source(main["scopes"][current], prior, "scope", f"root/cte[{prior}]")
        assert_source(main["scopes"]["root/cte[a]"], "order_stage_43", "scope", "root/cte[order_stage_43]")
        assert_source(main["scopes"]["root/cte[order_seed]"], "orders", "relation", "ops.orders")
    else:
        assert_source(main["scopes"]["root/cte[a]"], "orders", "relation", "ops.orders")
    assert {"kind": "unbound_value", "fragment": ":min_amount"} in main["scopes"]["root"]["gaps"]
    assert_finding(main, "join_fanout", "root", "ON active.customer_id = a.customer_id", "conditional risk")
    assert "SUM(a.amount)" in main["findings"][0]["related"]
    assert opaque["status"] == "partial"
    assert opaque["physical_sources"] == []
    assert_source(opaque["scopes"]["root"], "{{ relation }}", "unresolved", "{{ relation }}")
    assert independent["status"] == "complete"
    assert independent["physical_sources"] == ["ops.independent"]
    assert_finding(independent, "select_star", "root", "i.*", "structural fact")


def test_enterprise():
    sql = read_fixture("enterprise.sql")
    assert 200 <= len(sql.splitlines()) <= 300
    main, independent = analyze(sql)["statements"]
    assert main["status"] == "partial"
    assert main["physical_sources"] == [
        "compliance.eligibility", "compliance.manual_holds", "compliance.site_checks",
        "logistics.parcels", "logistics.scan_events", "reference.reporting_calendar",
        "reference.route_allocations", "reference.service_history",
    ]
    expected_paths = [
        ("root/cte[parcel_outcomes]", "sr", "scope", "root/cte[service_rules]"),
        ("root/cte[scan_candidates]", "p", "scope", "root/cte[parcel_events]"),
        ("root/cte[audit_inputs]/union[1]", "i", "scope", "root/cte[inspected]"),
        ("root/cte[audit_inputs]/union[2]", "h", "relation", "compliance.manual_holds"),
        ("root/cte[policy_baseline]", "t", "unresolved", "{{ policy_targets }}"),
        ("root/derived[cards]", "c", "scope", "root/cte[daily_cards]"),
        ("root", "cards", "scope", "root/derived[cards]"),
        ("root", "p", "scope", "root/cte[policy_baseline]"),
    ]
    for path, alias, kind, target in expected_paths:
        assert_source(main["scopes"][path], alias, kind, target)
    eligibility = main["scopes"]["root/cte[eligible_outcomes]/subquery[1]"]
    assert eligibility["correlated"] == {
        "o.event_day": "root/cte[parcel_outcomes]",
        "o.parcel_id": "root/cte[parcel_outcomes]",
    }
    assert {"kind": "unbound_value", "fragment": ":period_start"} in main["scopes"]["root/cte[parcel_events]"]["gaps"]
    assert {"kind": "relation_template", "fragment": "{{ policy_targets }}"} in main["scopes"]["root/cte[policy_baseline]"]["gaps"]
    assert main["scopes"]["root"]["dependency_gaps"] == [
        "root/cte[parcel_events]", "root/cte[policy_baseline]"
    ]
    # SQLGlot normalizes the Databricks DATEADD and DATE_TRUNC to timestamp nodes.
    assert {"Case", "TimestampAdd", "TimestampTrunc", "TryCast", "Window", "Union", "Group"} <= set(main["constructs"])
    assert_finding(main, "outer_join_null_rejection", "root/cte[inspected]", "sc.result = 'pass'", "conditional risk")
    assert_finding(main, "join_fanout", "root/cte[labelled_route_units]", "ON a.route_id = d.route_id", "conditional risk")
    assert independent["status"] == "complete"
    assert independent["physical_sources"] == ["reference.yard_directory"]
    assert_finding(independent, "select_star", "root", "sites.*", "structural fact")


def test_identifier_and_expression_templates_are_distinct():
    dynamic, expression, quoted = analyze(
        "SELECT * FROM IDENTIFIER(:name); SELECT {{ projection }} FROM ops.orders;"
        "SELECT '{{ ignored }}; text' AS label FROM ops.independent"
    )["statements"]
    assert dynamic["physical_sources"] == []
    assert dynamic["status"] == "partial"
    assert any(gap["kind"] == "identifier_parameter" and ":name" in gap["fragment"]
               for gap in dynamic["scopes"]["root"]["gaps"])
    assert expression["status"] == "unsupported"
    assert expression["gaps"][0]["fragment"] == "{{ projection }}"
    assert quoted["status"] == "complete"
    assert quoted["physical_sources"] == ["ops.independent"]


@pytest.mark.parametrize(("schema", "status"), [(None, "unknown_schema"), (ANCHOR_SCHEMA, "ambiguous_column")])
def test_unqualified_shared_column(schema, status):
    [statement] = analyze(
        "SELECT customer_id FROM ops.orders o JOIN ops.members m ON o.customer_id = m.customer_id",
        schema=schema,
    )["statements"]
    assert statement["status"] == "partial"
    assert {"kind": status, "fragment": "customer_id"} in statement["scopes"]["root"]["gaps"]


def test_schema_disambiguates_unqualified_column():
    [statement] = analyze(
        "SELECT amount FROM ops.orders o JOIN ops.members m ON o.customer_id = m.customer_id",
        schema=ANCHOR_SCHEMA,
    )["statements"]
    assert statement["status"] == "complete"
    assert statement["scopes"]["root"]["bindings"]["amount"] == "ops.orders"


def test_shadowed_relation_alias_binds_to_nearest_scope():
    [statement] = analyze(
        "SELECT o.order_id FROM ops.orders AS o WHERE EXISTS ("
        "SELECT 1 FROM ops.members AS o WHERE o.status = 'active' AND EXISTS ("
        "SELECT 1 FROM ops.events AS e WHERE e.customer_id = o.customer_id))"
    )["statements"]
    scopes = statement["scopes"]
    assert statement["status"] == "complete"
    assert scopes["root"]["bindings"]["o.order_id"] == "ops.orders"
    assert scopes["root/subquery[1]"]["bindings"]["o.status"] == "ops.members"
    assert scopes["root/subquery[1]/subquery[1]"]["correlated"] == {
        "o.customer_id": "ops.members"
    }


@pytest.mark.parametrize(("predicate", "expected"), [
    ("m.status = 'active'", True),
    ("o.amount > 0 AND (m.status = 'active')", True),
    ("m.status = 'active' OR m.status IS NULL", False),
    ("m.status <=> NULL", False),
    ("m.status = NULL", False),
    ("o.amount > 0", False),
])
def test_outer_join_controls(predicate, expected):
    [statement] = analyze(
        "SELECT o.order_id FROM ops.orders o LEFT JOIN ops.members m ON o.customer_id = m.customer_id "
        f"WHERE {predicate}"
    )["statements"]
    if expected:
        assert_finding(statement, "outer_join_null_rejection", "root", "m.status = 'active'", "conditional risk")
    else:
        assert statement["findings"] == []


def test_join_fanout_known_unique_lookalike():
    [statement] = analyze(
        "SELECT SUM(o.amount) FROM ops.orders o JOIN ops.members m ON m.customer_id = o.customer_id",
        unique_keys={"ops.members": {"customer_id"}},
    )["statements"]
    assert statement["findings"] == []


def test_anchor_without_schema_preserves_gap_and_independent_finding():
    main, _, independent = analyze(read_fixture("anchor.sql"))["statements"]
    assert main["scopes"]["root"]["dependency_gaps"] == [
        "root/cte[a]", "root/derived[active]/cte[a]"
    ]
    assert main["findings"] == []
    assert_finding(independent, "select_star", "root", "i.*", "structural fact")


def test_template_in_qualified_name_stays_opaque():
    opaque, independent = analyze(
        "SELECT * FROM {{ catalog }}.events; SELECT i.* FROM ops.independent i"
    )["statements"]
    assert opaque["status"] == "unsupported"
    assert opaque["physical_sources"] == []
    assert opaque["gaps"] == [{"kind": "unsupported_template", "fragment": "{{ catalog }}"}]
    assert independent["status"] == "complete"


def test_unqualified_column_in_unnamed_template_source():
    [statement] = analyze("SELECT amount FROM {{ relation }}")["statements"]
    assert statement["status"] == "partial"
    assert statement["physical_sources"] == []
    assert {"kind": "unknown_schema", "fragment": "amount"} in statement["scopes"]["root"]["gaps"]


def test_opaque_dependency_and_independent_recovery():
    main, broken, independent = analyze(
        "WITH hidden AS (SELECT t.amount FROM {{ details }} AS t) "
        "SELECT SUM(h.amount) FROM hidden h JOIN ops.members m ON h.amount = m.customer_id; "
        "SELECT FROM; SELECT i.* FROM ops.independent i"
    )["statements"]
    assert main["status"] == "partial"
    assert main["scopes"]["root"]["dependency_gaps"] == ["root/cte[hidden]"]
    assert main["findings"] == []
    assert broken["status"] == "unsupported"
    assert broken["gaps"][0]["kind"] == "parse_error"
    assert independent["status"] == "complete"
    assert_finding(independent, "select_star", "root", "i.*", "structural fact")


def test_opaque_statement_and_untrusted_block_boundary():
    opaque, following = analyze("SET sample_mode = true; SELECT i.* FROM ops.independent i")["statements"]
    assert opaque["status"] == "unsupported"
    assert following["status"] == "partial"
    assert following["gaps"][0]["kind"] == "unmodeled_session_context"
    [block] = analyze("BEGIN SELECT 1; SELECT i.* FROM ops.independent i; END;")["statements"]
    assert block["status"] == "unsupported"
    assert block["gaps"][0]["kind"] == "unmodeled_statement_boundary"
    assert block["findings"] == []


def test_semi_join_marks_incomplete_source_coverage():
    [statement] = analyze(
        "SELECT o.order_id FROM ops.orders o LEFT SEMI JOIN ops.members m "
        "ON o.customer_id = m.customer_id"
    )["statements"]
    assert statement["status"] == "partial"
    assert any(
        item["kind"] == "unsupported_join" and "ops.members" in item["fragment"]
        for item in statement["scopes"]["root"]["gaps"]
    )


@pytest.mark.parametrize("filename", ["anchor.sql", "long_chain.sql", "enterprise.sql"])
def test_determinism_and_evidence_boundary(filename):
    sql = read_fixture(filename)
    schema = None if filename == "enterprise.sql" else ANCHOR_SCHEMA
    first = analyze(sql, schema=schema)
    second = analyze(sql, schema=schema)
    encoded = json.dumps(first, sort_keys=True, ensure_ascii=False).encode("utf-8")
    assert encoded == json.dumps(second, sort_keys=True, ensure_ascii=False).encode("utf-8")
    assert all(
        finding["evidence"] in {"structural fact", "conditional risk"}
        for statement in first["statements"]
        for finding in statement["findings"]
    )
    print(filename, hashlib.sha256(encoded).hexdigest())
