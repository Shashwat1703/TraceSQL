import asyncio
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json

import pytest
from playwright.sync_api import expect
from starlette.requests import Request

from tracesql.static import analyze
from tracesql.web.static_api import BODY_LIMIT, analyze_request

from test_browser import ROOT, VIEWPORTS, capture

PATH = "/api/static-xray/analyze"
PARCEL = ROOT / "examples/static/parcel_scorecard.sql"
ORACLE = "ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2"


def submit(page):
    with page.expect_response(lambda response: response.url.endswith(PATH)) as response:
        page.get_by_role("button", name="Analyze SQL").click()
    return response.value.text()


def selected_sql(page):
    return page.locator(".cm-editor").evaluate("""async node => {
        const script = document.querySelector('script[src$="/static-live.js"], script[src$="/debugger.js"]');
        const {EditorView} = await import(new URL('./vendor/workbench.js', script.src));
        const {doc, selection} = EditorView.findFromDOM(node).state;
        return doc.sliceString(selection.main.from, selection.main.to);
    }""")


def selection_start(page):
    return page.locator(".cm-editor").evaluate("""async node => {
        const script = document.querySelector('script[src$="/static-live.js"]');
        const {EditorView} = await import(new URL('./vendor/workbench.js', script.src));
        return EditorView.findFromDOM(node).state.selection.main.from;
    }""")


@pytest.mark.parametrize("size", VIEWPORTS)
def test_live_parcel(browser, servers, size):
    base = servers["local"]
    with browser.new_context(viewport=dict(zip(("width", "height"), size))) as context:
        page = context.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        assert page.goto(base + "/static-xray").ok
        expect(page.locator("[data-status]")).to_have_text("Empty workspace")
        page.get_by_label("SQL example").select_option(label="Parcel scorecard")
        expect(page.locator("[data-lines]")).to_have_text("232 lines")
        raw = submit(page)
        expect(page.locator("[data-status]")).to_have_text("Incomplete")
        report = json.loads(raw)
        assert raw == analyze(PARCEL.read_text(encoding="utf-8")).to_json()
        assert len(raw.encode()) == 92734 and sha256(raw.encode()).hexdigest() == ORACLE
        scopes = [scope for statement in report["statements"] for scope in statement["scopes"]]
        edges = [edge for statement in report["statements"] for edge in statement["dependencies"]]
        assert (len(scopes), len(edges), len(report["source_relations"]), len(report["findings"])) == (21, 32, 9, 7)
        assert sum(scope["kind"] == "cte" for scope in scopes) == 15
        assert sum(bool(finding["navigation"]) for finding in report["findings"]) == 6
        expect(page.locator("[data-finding-id]")).to_have_count(7)
        expect(page.locator(".graph-node")).to_have_count(31)
        assert page.locator(".graph-edge").evaluate_all(
            "(edges) => edges.map(e => [e.dataset.source, e.dataset.target, e.dataset.kind]).sort()"
        ) == sorted([edge["source_id"], edge["target_id"], edge["kind"]] for edge in edges)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        capture(page, f"refined-parcel-{size[0]}x{size[1]}.png")

        page.get_by_role("button", name="Expand graph").click()
        graph = page.locator("[data-graph]")
        svg = graph.locator("svg")
        before = svg.get_attribute("viewBox")
        page.get_by_role("button", name="Zoom in").click()
        assert svg.get_attribute("viewBox") != before
        graph.focus()
        before = svg.get_attribute("viewBox")
        page.keyboard.press("ArrowRight")
        assert svg.get_attribute("viewBox") != before
        page.get_by_role("button", name="Fit", exact=True).click()
        node = graph.locator('[data-node-id="s1/root/cte[inspected]"]')
        node.click()
        expect(node).to_have_attribute("aria-pressed", "true")
        assert page.locator(".graph-edge.graph-connected").count() > 0
        if size == (1920, 1080):
            capture(page, "live-graph-expanded.png")
        page.keyboard.press("Escape")
        expect(page.locator("[data-selected]")).to_contain_text("s1/root/cte[inspected]")
        expect(page.locator('#live-structure [data-pick="s1/root/cte[inspected]"]')).to_have_attribute("aria-pressed", "true")
        outer = next(item for item in report["findings"] if item["rule_id"] == "outer_join_null_rejection")
        page.locator("[data-findings]").get_by_role("button", name="Outer JOIN Null Rejection").click()
        assert selected_sql(page) == outer["navigation"]["sql"]
        expect(page.locator("[data-location]")).to_have_text("Verified source range")
        if size == (1920, 1080):
            capture(page, "live-verified-navigation.png")
        page.locator("[data-findings]").get_by_role("button", name="NOT IN with NULL").click()
        expect(page.locator("[data-location]")).to_contain_text("fallback")

        page.get_by_role("button", name="Filter findings", exact=True).click()
        for field in ('rule_id', 'severity', 'evidence', 'scope_id'):
            page.locator(f'[data-filter="{field}"]').select_option(outer[field])
        expect(page.locator("[data-finding-id]")).to_have_count(7)
        page.get_by_role("button", name="Apply", exact=True).click()
        expect(page.locator("#filters")).not_to_be_visible()
        expect(page.locator("[data-finding-id]")).to_have_count(1)
        if size == (1920, 1080):
            capture(page, "refined-applied-filters.png")
        page.get_by_role("button", name="Clear all filters").click()
        expect(page.locator("[data-finding-id]")).to_have_count(7)
        page.get_by_label("Search SQL structure").fill("policy_baseline")
        expect(page.locator('#live-structure [data-pick="s1/root/cte[policy_baseline]"]')).to_be_visible()
        page.get_by_label("Search SQL structure").fill("")
        page.get_by_role("button", name="View coverage").click()
        expect(page.locator("[data-coverage]")).to_contain_text("Coverage gaps")
        expect(page.locator("[data-structure]")).to_contain_text("Unresolved inputs")
        if size == (1920, 1080):
            page.get_by_label("Search SQL structure").fill("policy")
            page.locator("[data-coverage]").get_by_role("heading", name="Coverage gaps", exact=True).evaluate(
                "heading => heading.scrollIntoView({block: 'start'})"
            )
            page.get_by_role("button", name="Dependency Explorer help").click()
            capture(page, "refined-coverage-help.png")
            page.keyboard.press("Escape")
            page.get_by_label("Search SQL structure").fill("")
        page.get_by_role("tab", name="Dependency Table", exact=True).click()
        expect(page.locator("[data-dependency-edge]")).to_have_count(32)
        first = page.locator("[data-edges] tbody button").first
        first.focus()
        first.press("Enter")
        expect(first).to_have_attribute("aria-pressed", "true")

        with page.expect_download() as download:
            page.get_by_role("button", name="Export JSON").click()
        assert download.value.path().read_bytes() == raw.encode()
        page.get_by_label("Expected output grain").fill("region")
        expect(page.locator("[data-status]")).to_have_text("Stale report")
        expect(page.get_by_role("button", name="Export stale JSON")).to_be_disabled()
        expect(page.locator("[data-findings]")).not_to_be_visible()
        page.get_by_role("button", name="View Previous Results").click()
        expect(page.get_by_role("button", name="Export stale JSON")).to_be_enabled()
        page.locator("[data-findings]").get_by_role("button", name="Outer JOIN Null Rejection").click()
        expect(page.locator("[data-location]")).to_contain_text("disabled")
        assert not errors
        assert all(url.startswith(base + "/") for url in requests)


def test_simple_and_competing_requests(browser, servers):
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/static-xray")
        editor = page.get_by_role("textbox", name="Databricks SQL")
        editor.fill("SELECT d.* FROM demo.yard AS d")
        assert json.loads(submit(page))["findings"][0]["rule_id"] == "select_star"
        expect(page.locator("[data-status]")).to_have_text("Completed")
        capture(page, "live-simple-1440x900.png")
        page.get_by_role("button", name="Find", exact=True).click()
        expect(page.locator(".cm-search")).to_be_visible()
        page.keyboard.press("Escape")

        delayed = []
        page.route("**" + PATH, lambda route: delayed.append(route))
        editor.fill("SELECT * orders")
        page.get_by_role("button", name="Analyze SQL").click()
        expect(page.locator("[data-status]")).to_have_text("Analyzing")
        expect(page.get_by_role("button", name="Analyze SQL")).to_be_disabled()
        editor.fill("SELECT '<img src=x onerror=alert(1)>' AS safe_text")
        page.get_by_role("button", name="Analyze SQL").click()
        expect(page.locator("[data-status]")).to_have_text("Analyzing")
        assert len(delayed) == 2
        delayed[1].fulfill(response=delayed[1].fetch())
        expect(page.locator("[data-status]")).to_have_text("Completed")
        delayed[0].fulfill(response=delayed[0].fetch())
        expect(page.locator("[data-json]")).to_contain_text("onerror=alert(1)", use_inner_text=False)
        expect(page.locator(".sql-diagnostic-token, .sql-diagnostic-insertion")).to_have_count(0)
        assert page.locator('img[src="x"]').count() == 0
        assert not json.loads(page.locator("[data-json]").text_content())["findings"]
        page.unroute("**" + PATH)

        editor.fill("CREATE TABLE demo.sample (id INT)")
        assert json.loads(submit(page))["status"] == "unsupported"
        expect(page.locator("[data-status]")).to_have_text("Unsupported")
        editor.fill("SELECT '" + "x" * 32768 + "'")
        assert json.loads(submit(page))["gaps"][0]["code"] == "input_byte_limit"
        expect(page.locator("[data-status]")).to_have_text("Rejected")
        editor.fill("SELECT 1")
        page.route("**" + PATH, lambda route: route.fulfill(status=503, body="unavailable"))
        submit(page)
        expect(page.locator("[data-status]")).to_have_text("Failed")
        page.unroute("**" + PATH)
        assert json.loads(submit(page))["status"] == "completed"


def test_long_chain_and_unicode_navigation(browser, servers):
    sql = (ROOT / "tests/feasibility/fixtures/static/long_chain.sql").read_text(encoding="utf-8")
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(servers["local"] + "/static-xray")
        editor = page.get_by_role("textbox", name="Databricks SQL")
        editor.fill(sql)
        report = json.loads(submit(page))
        scope_count = sum(len(stmt["scopes"]) for stmt in report["statements"])
        assert scope_count > 21
        node_ids = {scope["id"] for stmt in report["statements"] for scope in stmt["scopes"]}
        node_ids.update(relation["id"] for relation in report["source_relations"])
        node_ids.update(edge[field] for stmt in report["statements"] for edge in stmt["dependencies"]
                        for field in ("source_id", "target_id"))
        assert page.locator(".graph-node").evaluate_all(
            "(nodes) => nodes.map(node => node.dataset.nodeId).sort()"
        ) == sorted(node_ids)
        assert page.locator(".graph-node").evaluate_all(
            "(nodes) => new Set(nodes.map(n => n.getAttribute('transform'))).size"
        ) == page.locator(".graph-node").count()
        source = "-- 😀\nSELECT t.`quoted key` FROM demo.table_${region} t WHERE t.`quoted key` = NULL AND t.`quoted key` = NULL"
        editor.fill(source)
        report = json.loads(submit(page))
        controls = page.locator("[data-findings]").get_by_role("button", name="NULL Comparison")
        assert len(report["findings"]) == 2
        starts = []
        for index, finding in enumerate(report["findings"]):
            assert finding["navigation"] is not None
            controls.nth(index).click()
            assert selected_sql(page) == finding["navigation"]["sql"]
            assert selection_start(page) == len(source[:finding["navigation"]["start"]].encode("utf-16-le")) // 2
            starts.append(finding["navigation"]["start"])
        assert len(set(starts)) == 2


def test_http_contract_and_public_boundary(browser, servers):
    with browser.new_context() as context:
        base = servers["local"]
        endpoint = base + PATH
        headers = {"Origin": base}
        payload = {"sql": "SELECT region, COUNT(*) FROM demo.routes GROUP BY region",
                   "expected_grain": ["region"]}
        response = context.request.post(endpoint, data=payload, headers=headers)
        assert response.status == 200 and response.text() == analyze(**payload).to_json()
        assert response.headers["cache-control"] == "no-store"
        assert context.request.post(endpoint, data=payload).status == 403
        assert context.request.post(endpoint, data=payload, headers={"Origin": "http://example.test"}).status == 403
        assert context.request.post(endpoint, data={"sql": 42}, headers=headers).status == 422
        assert context.request.post(endpoint, data=b"bad", headers=headers | {"Content-Type": "application/json"}).status == 400
        assert context.request.post(endpoint, data={"sql": "x" * BODY_LIMIT}, headers=headers).status == 413
        duplicate = context.request.post(endpoint, data=payload | {"expected_grain": ["region", "REGION"]}, headers=headers)
        assert duplicate.json()["gaps"][0]["code"] == "invalid_expected_grain"
        public = servers["public-demo"]
        assert context.request.post(public + PATH, data=payload, headers={"Origin": public}).status == 404
        page = context.new_page()
        page.goto(public + "/static-xray")
        assert page.get_by_role("button", name="Analyze SQL").count() == 0


def test_stream_budget_without_content_length():
    received = 0

    async def receive():
        nonlocal received
        received += 1
        assert received <= 2
        chunk = b"x" * (BODY_LIMIT if received == 1 else 1)
        return {"type": "http.request", "body": chunk, "more_body": True}

    scope = {"type": "http", "scheme": "http", "path": PATH, "client": ("127.0.0.1", 54321),
             "headers": [(b"host", b"127.0.0.1"), (b"origin", b"http://127.0.0.1"),
                         (b"content-type", b"application/json")]}
    with ThreadPoolExecutor(max_workers=1) as pool:
        response = pool.submit(lambda: asyncio.run(analyze_request(Request(scope, receive)))).result()
    assert response.status_code == 413 and received == 2


def test_refined_layout_and_history(browser, servers):
    with browser.new_context(viewport={"width": 1366, "height": 700}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/static-xray")
        page.get_by_label("SQL example").select_option(label="Parcel scorecard")
        expect(page.locator("[data-lines]")).to_have_text("232 lines")
        raw = submit(page)
        expect(page.locator("[data-selected]")).to_contain_text("Window Order Ties")
        assert page.evaluate("""async () => {
            const {findingTitle} = await import('/assets/static-language.js');
            return ['join_fanout', 'window_order_ties', 'not_in_null', 'future_rule'].map(findingTitle);
        }""") == ["JOIN Fanout", "Window Order Ties", "NOT IN with NULL", "Future Rule"]
        page.get_by_role("button", name="Expand Finding Details").click()
        expect(page.get_by_role("dialog", name="Finding Details")).to_contain_text("Synthetic illustration")
        capture(page, "refined-finding-details.png")
        page.keyboard.press("Escape")
        expect(page.get_by_role("button", name="Expand Finding Details")).to_be_focused()
        for panel, filename in [("SQL Editor", "editor"), ("Analysis Findings", "findings")]:
            page.get_by_role("button", name="Expand " + panel, exact=True).click()
            capture(page, f"refined-expanded-{filename}.png")
            page.get_by_role("button", name="Restore " + panel, exact=True).click()
        height = page.locator(".live-editor").bounding_box()["height"]
        page.get_by_role("button", name="Hide Dependency Explorer").click()
        assert page.locator(".live-editor").bounding_box()["height"] > height
        capture(page, "refined-editor-reclaimed.png")
        page.get_by_role("button", name="Hide SQL Structure").click()
        page.get_by_role("button", name="Layout & Panels").click()
        layout = page.get_by_role("dialog", name="Workspace Layout")
        expect(layout.get_by_label("SQL Structure")).not_to_be_checked()
        layout.get_by_label("Dependency Explorer").check()
        slider = layout.get_by_role("slider", name="Editor height")
        slider.click(position={"x": 12, "y": 5})
        assert int(slider.input_value()) < 75
        slider.press("End")
        expect(slider).to_have_value("75")
        layout.get_by_role("button", name="Close", exact=True).click()
        assert page.locator("[data-json]").text_content() == raw
        page.get_by_label("Orientation").select_option("TB")
        page.get_by_role("button", name="Expand graph", exact=True).click()
        graph = page.locator("[data-graph]")
        expect(graph).to_have_attribute("data-orientation", "TB")
        capture(page, "refined-vertical-graph.png")
        before = graph.locator("svg").get_attribute("viewBox")
        graph.hover()
        page.mouse.wheel(0, 200)
        assert graph.locator("svg").get_attribute("viewBox") == before
        page.keyboard.press("Escape")
        page.get_by_role("tab", name="Dependency Table").click()
        page.get_by_label("Search dependencies").fill("inspected")
        assert 0 < page.locator("[data-dependency-edge]").count() < 32
        capture(page, "refined-dependency-table.png")
        page.get_by_role("button", name="Filter findings").click()
        page.locator('[data-filter="rule_id"]').select_option("join_fanout")
        page.get_by_role("button", name="Reset", exact=True).click()
        expect(page.locator('[data-filter="rule_id"]')).to_have_value("")
        page.locator('[data-filter="rule_id"]').select_option("join_fanout")
        page.get_by_role("button", name="Cancel").click()
        expect(page.locator("[data-finding-id]")).to_have_count(7)
        editor = page.get_by_role("textbox", name="Databricks SQL")
        editor.press("Control+Home")
        page.keyboard.insert_text("-- comment added after analysis\n")
        expect(page.locator("[data-stale-notice]")).to_be_visible()
        expect(page.locator("[data-findings]")).not_to_be_visible()
        capture(page, "refined-stale-hidden.png")
        page.get_by_role("button", name="View Previous Results").click()
        page.locator("[data-findings]").get_by_role("button", name="Window Order Ties").click()
        expect(page.locator("[data-location]")).to_contain_text("disabled")
        with page.expect_download() as download:
            page.get_by_role("button", name="Export stale JSON").click()
        assert download.value.path().read_bytes() == raw.encode()
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("button", name="Cancel", exact=True).click()
        expect(page.locator("[data-status]")).to_have_text("Stale report")
        waiting = []
        page.route("**" + PATH, lambda route: waiting.append(route))
        page.get_by_role("button", name="Analyze SQL").click()
        expect(page.locator("[data-status]")).to_have_text("Analyzing")
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("dialog", name="Clear current investigation?").get_by_role("button", name="Clear Workspace").click()
        expect(page.locator("[data-status]")).to_have_text("Empty workspace")
        assert len(waiting) == 1
        waiting[0].fulfill(response=waiting[0].fetch())
        expect(page.locator("[data-json]")).to_be_empty()
        expect(page.get_by_role("button", name="Export JSON")).to_be_disabled()
        capture(page, "refined-cleared.png")
        prefs = page.evaluate("JSON.parse(localStorage.getItem('tracesql.static.layout.v1'))")
        assert set(prefs) == {"hidden", "orientation", "left", "right", "editor", "findings"}
        page.reload()
        expect(page.locator("[data-panel=structure]")).not_to_be_visible()
        expect(page.get_by_label("Orientation")).to_have_value("TB")
        page.get_by_role("button", name="Layout & Panels").click()
        page.get_by_role("button", name="Reset Layout").click()
        expect(layout.get_by_label("SQL Structure")).to_be_checked()
        layout.get_by_role("button", name="Close", exact=True).click()
        page.evaluate("localStorage.setItem('tracesql.static.layout.v1', '{invalid')")
        page.reload()
        expect(page.locator("[data-panel=structure]")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
