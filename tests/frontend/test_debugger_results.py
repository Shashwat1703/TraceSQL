from dataclasses import replace
from hashlib import sha256
import json
import re

import pytest
from playwright.sync_api import expect

from test_browser import VIEWPORTS, capture
from test_debugger_browser import PATH, load, run, validate
from test_static_live import selected_sql
from tracesql.generalized import BusinessKey, Grain, PlannerLimits, run_generalized
from tracesql.web.debugger_examples import DIRECTORY


def open_results(page):
    page.get_by_role("button", name="View Results", exact=True).click()
    workspace = page.get_by_role("region", name="Investigation Results")
    expect(workspace.get_by_role("heading", name="Investigation Results")).to_be_focused()
    page.evaluate("window.scrollTo(0, 0)")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    return workspace


def metric(workspace, label, value):
    item = workspace.locator(".result-metric").filter(has_text=label)
    expect(item.locator("strong")).to_have_text(value)


def fact(parent, label, value):
    element = parent.get_by_text(label, exact=True).and_(parent.locator("dt"))
    expect(element.locator("xpath=following-sibling::dd[1]")).to_have_text(value)


@pytest.mark.parametrize(
    "size,profile",
    [(VIEWPORTS[0], "enterprise"), (VIEWPORTS[1], "csv-native"), (VIEWPORTS[2], "native")],
)
def test_result_views_match_canonical_evidence(browser, servers, size, profile):
    width, height = size
    base = servers["local"]
    with browser.new_context(viewport={"width": width, "height": height}) as context:
        page = context.new_page()
        errors, failures, off_origin = [], [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("requestfailed", lambda request: failures.append(request.url))
        page.on("request", lambda request: off_origin.append(request.url) if not request.url.startswith(base + "/") else None)
        page.goto(base + "/data-debugger")
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#main")).to_be_focused()
        load(page, profile)
        assert validate(page)["ready"]
        raw = run(page)
        assert raw == (DIRECTORY / f"{profile}.json").read_bytes()
        report = json.loads(raw)
        workspace = open_results(page)
        expect(workspace.locator("[data-result-badges]").get_by_text("Baseline verified", exact=True)).to_be_visible()
        details = workspace.get_by_role("region", name="Checkpoint evidence")
        if profile == "enterprise":
            metric(workspace, "Snapshot Source Rows", "15")
            metric(workspace, "Final Output Rows", "3")
            metric(workspace, "Retained Non-NULL Total", "15.00")
            expect(workspace.get_by_text("1 group has a NULL aggregate")).to_be_visible()
            expect(workspace.get_by_text("Business-key attribution partial")).to_be_visible()
            graph = workspace.get_by_role("region", name=re.compile("Checkpoint dependency graph"))
            assert graph.locator("polyline[data-source='relation:ledger'][data-target='cte:posted']").count() == 1
            graph.get_by_role("button", name=re.compile("^mapped,")).press("Enter")
            expect(graph.get_by_role("button", name=re.compile("^mapped,"))).to_have_attribute("aria-pressed", "true")
            expect(details.get_by_role("heading", name="mapped · LEFT JOIN 1")).to_be_visible()
            fact(details, "Input rows", "6")
            fact(details, "Output rows", "7")
            fact(details, "Unmatched incoming rows", "2")
            fact(details, "Extra rows from multiple matches", "1")
            expect(details.get_by_role("region", name="Business-key multiplicity")).to_contain_text("L1")
            expect(workspace.get_by_role("region", name="Submitted SQL").locator("mark")).to_have_text("mapped")
            capture(page, "generalized-checkpoints-1920x1080.png")
            workspace.get_by_role("button", name="Go to SQL Editor").click()
            assert selected_sql(page) == "mapped"
            workspace = open_results(page)
            graph = workspace.get_by_role("region", name=re.compile("Checkpoint dependency graph"))
            graph.press("Control+f")
            expect(page.get_by_role("textbox", name="Find SQL")).to_be_focused()
            page.get_by_role("button", name="Close Find").click()
            workspace = open_results(page)
            graph.get_by_role("button", name=re.compile("^posted,")).press("Enter")
            expect(details.get_by_role("heading", name="posted · WHERE")).to_be_visible()
            fact(details, "TRUE · retained", "6")
            fact(details, "FALSE · removed", "1")
            fact(details, "UNKNOWN · removed", "0")
            details.get_by_role("button", name="View Generated SQL").click()
            expected = next(query["sql"] for query in report["diagnostic_sql"] if query["id"] == "cte:posted/where")
            expect(workspace.get_by_label("Selected SQL text")).to_have_text(expected)
            expect(workspace.get_by_role("tab", name="Diagnostic SQL")).to_be_focused()
            workspace.get_by_role("tab", name="Business Grain").click()
            fact(workspace.get_by_role("tabpanel", name="Business Grain"), "Outcome", "Satisfied")
            workspace.get_by_role("tab", name="Contributions").click()
            contributions = workspace.get_by_role("tabpanel", name="Contributions")
            expect(contributions.get_by_role("row", name=re.compile(r"^Q1 E1 P5 NULL$")).first).to_be_visible()
        else:
            metric(workspace, "Reference Total", "35000.00")
            metric(workspace, "Observed Total", "25000.00")
            metric(workspace, "Net Contribution Change", "-10000.00")
            metric(workspace, "Distinct Business Keys", "3 → 2")
            chart = workspace.get_by_role("group", name="Contribution changes from reference to observed total")
            expect(chart).to_contain_text("+10000.00")
            expect(chart).to_contain_text("-20000.00")
            workspace.locator("[data-result-pipeline]").get_by_role("button", name=re.compile("INNER JOIN")).click()
            fact(details, "Input rows", "3")
            fact(details, "Output rows", "3")
            fact(details, "Unmatched incoming rows", "1")
            assert details.get_by_role("row", name="T002 0 1").count() == 1
            capture(page, f"comparator-waterfall-{width}x{height}.png")
            baseline_tab = workspace.get_by_role("tab", name="Final Output")
            baseline_tab.focus()
            page.keyboard.press("ArrowRight")
            key_tab = workspace.get_by_role("tab", name="Business Keys")
            expect(key_tab).to_be_focused()
            assert key_tab.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'")
            keys = workspace.get_by_role("tabpanel", name="Business Keys")
            expect(keys.get_by_role("row", name=re.compile("T002.*Join.*-20000.00"))).to_be_visible()
            keys.get_by_label("Key observations").select_option("unmatched")
            expect(keys.get_by_role("row")).to_have_count(2)
            keys.get_by_label("Filter business keys").fill("T001")
            expect(keys.get_by_text("No reported keys match your filters.")).to_be_visible()
            workspace.get_by_role("tab", name="Contributions").click()
            expect(workspace.get_by_role("tabpanel", name="Contributions").get_by_role("row",
                name=re.compile(r"^T002 20000\.00 Absent -20000\.00$"))).to_be_visible()
            workspace.get_by_role("tab", name="Business Grain").click()
            expect(workspace.get_by_role("tabpanel", name="Business Grain")).to_contain_text("Grain validation is unavailable")
        workspace.get_by_role("tab", name="Coverage & Provenance").click()
        expect(workspace.get_by_role("tabpanel", name="Coverage & Provenance")).to_contain_text(
            report["provenance"]["input_sha256"])
        with page.expect_download() as exported:
            page.get_by_role("button", name="Export JSON").click()
        assert exported.value.path().read_bytes() == raw
        page.get_by_role("button", name="View Configuration").click()
        expect(page.get_by_role("button", name="View Results")).to_be_focused()
        expect(workspace).to_be_hidden()
        assert not errors and not off_origin and not failures


def real_limited_report(enterprise_data):
    sql, snapshot = enterprise_data
    return run_generalized(
        sql, snapshot, business_key=BusinessKey("ledger", "id"),
        grain=Grain(("quarter", "entity", "product")), checkpoints=("cte:mapped/join:1",),
        limits=replace(PlannerLimits(), key_evidence=2),
    ).to_json()


@pytest.fixture
def enterprise_data():
    from tracesql.csv_ingest import CsvSource, ingest_csv
    from tracesql.native_report import Column
    from tracesql.web.debugger_examples import read_example

    example = read_example("enterprise")
    config = example["configuration"]
    sources = tuple(CsvSource(item["relation"], DIRECTORY / f"{item['relation']}.csv",
                              tuple(Column(col["name"], col["type"]) for col in item["columns"]), item["null_marker"])
                    for item in config["sources"])
    dataset = ingest_csv(sources, snapshot_id=config["snapshot_id"], population=config["snapshot_id"],
                         completeness=config["completeness"])
    assert dataset.snapshot is not None
    return example["sql"], dataset.snapshot


def test_partial_and_historical_evidence(browser, servers, enterprise_data):
    raw = real_limited_report(enterprise_data)
    report = json.loads(raw)
    assert report["hidden_checkpoints"] == 21
    assert report["omitted_evidence_items"] > 0
    assert report["baseline_rows"] == 3
    with browser.new_context(viewport={"width": 1366, "height": 768}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/data-debugger")
        load(page, "enterprise")
        assert validate(page)["ready"]
        page.route("**" + PATH + "run", lambda route: route.fulfill(status=200, content_type="application/json", body=raw))
        assert run(page) == raw.encode()
        workspace = open_results(page)
        expect(workspace.get_by_text(re.compile("Partial evidence.*21 checkpoints excluded"))).to_be_visible()
        details = workspace.get_by_role("region", name="Checkpoint evidence")
        fact(details, "Input rows", "Unavailable")
        fact(details, "Output rows", "7")
        assert details.get_by_text(re.compile("Partial details")).count() >= 1
        expect(workspace.get_by_role("region", name="Checkpoint table").get_by_role("row").filter(
            has_text="posted").first).to_contain_text("Detail unavailable")
        capture(page, "partial-checkpoint-report-1366x768.png")
        page.get_by_role("button", name="View Configuration").click()
        page.get_by_label("Population completeness").select_option("partial")
        assert page.get_by_role("button", name="View Results", exact=True).is_hidden()
        page.get_by_role("button", name="View Previous Results").click()
        workspace = open_results(page)
        expect(workspace.get_by_text(re.compile("Previous diagnostics · Configuration changed"))).to_be_visible()
        expect(workspace.get_by_role("button", name="Go to SQL Editor")).to_be_disabled()
        page.get_by_role("button", name="Hide Previous Results").click()
        expect(workspace).to_be_hidden()
        expect(page.get_by_role("button", name="Export stale JSON")).to_be_disabled()
        page.unroute("**" + PATH + "run")
        page.get_by_label("Expected output grain").fill("quarter")
        assert validate(page)["ready"]
        violated = json.loads(run(page))
        assert violated["grain"]["outcome"] == "violated"
        assert violated["grain"]["duplicates"] == [[["Q1"], 3]]
        workspace = open_results(page)
        workspace.get_by_role("tab", name="Business Grain").click()
        grain = workspace.get_by_role("tabpanel", name="Business Grain")
        fact(grain, "Outcome", "Violated")
        expect(grain.get_by_role("row", name="Q1 3")).to_be_visible()
        capture(page, "grain-violation-1366x768.png")
        page.get_by_role("button", name="View Configuration").click()
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("dialog").get_by_role("button", name="Clear Workspace").click()
        assert page.get_by_role("button", name="View Results", exact=True).is_hidden()
        expect(page.locator("[data-result-evidence='grain']")).to_be_empty()


def test_public_results_and_report_byte_budget_summary(browser, servers, enterprise_data):
    sql, snapshot = enterprise_data
    limited = run_generalized(sql, snapshot, limits=replace(PlannerLimits(), report_bytes=4096)).to_json()
    report = json.loads(limited)
    assert report["baseline_verification"] == "verified" and report["baseline"] is None
    assert "checkpoints" in report["omitted_sections"] and report["baseline_rows"] == 3
    assert report["provenance"]["input_sha256"] == sha256(sql.encode()).hexdigest()
    base = servers["public-demo"]
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        page.goto(base + "/data-debugger?example=enterprise")
        expect(page.locator("[data-results]")).to_contain_text("Stored synthetic report")
        workspace = open_results(page)
        expect(workspace.get_by_text(re.compile("Stored synthetic report"))).to_be_visible()
        assert not page.get_by_role("button", name="Run Diagnostics").count()
        assert not page.locator('input[type="file"]').count()
        capture(page, "public-synthetic-results-1440x900.png")
        page.route("**/examples/enterprise/report", lambda route:
                   route.fulfill(status=200, content_type="application/json", body=limited))
        page.get_by_label("Diagnostic example").select_option("enterprise")
        expect(workspace.get_by_text(re.compile("Sections omitted by byte budget"))).to_be_visible()
        metric(workspace, "Final Output Rows", "3")
        metric(workspace, "Checkpoint Evidence", "Unavailable")
        expect(workspace.get_by_role("tabpanel", name="Final Output")).to_contain_text("Output rows are unavailable")
        assert workspace.get_by_role("tabpanel", name="Final Output").get_by_role("table").count() == 0
