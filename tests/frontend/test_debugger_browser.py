import json
import re

import pytest
from playwright.sync_api import expect

from test_browser import VIEWPORTS, capture
from test_owner_acceptance import drag
from test_static_live import selected_sql
from tracesql.web.debugger_examples import DIRECTORY

PATH = "/api/data-debugger/"


def load(page, profile="generalized"):
    picker = page.get_by_label("Diagnostic example")
    assert picker.locator('option[value=""]').evaluate("option => option.disabled && option.selected")
    picker.select_option(profile)
    expect(picker).to_have_value("")
    count = 3 if profile == "enterprise" else 2
    expect(page.locator("[data-mapping-count]")).to_have_text(f"{count} / {count} sources mapped")
    expect(page.locator("[data-graph] .node-relation")).to_have_count(count)


def validate(page):
    with page.expect_response(lambda response: response.url.endswith(PATH + "validate")) as receive:
        page.get_by_role("button", name="Validate Configuration").click()
    payload = receive.value.json()
    if payload["ready"]:
        expect(page.get_by_role("button", name="Run Diagnostics")).to_be_enabled()
    return payload


def run(page):
    with page.expect_response(lambda response: response.url.endswith(PATH + "run")) as receive:
        page.get_by_role("button", name="Run Diagnostics").click()
    expect(page.locator("[data-results]")).to_contain_text("Current diagnostics")
    return receive.value.body()


@pytest.mark.parametrize("size,profile", list(zip(VIEWPORTS, ["enterprise", "csv-native", "native"], strict=True)))
def test_debugger_real_investigation_and_evidence(browser, servers, size, profile):
    base = servers["local"]
    width, height = size
    with browser.new_context(viewport={"width": width, "height": height}) as context:
        page = context.new_page()
        errors, off_origin, failed = [], [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("request", lambda request: off_origin.append(request.url) if not request.url.startswith(base + "/") else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        page.goto(base)
        page.get_by_role("navigation").get_by_role("link", name="Data Debugger").click()
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#main")).to_be_focused()
        load(page, profile)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        editor = page.get_by_role("textbox", name="DuckDB SQL")
        assert editor.count() == 1
        dataset = page.locator("[data-dataset]").first
        source = "ledger" if profile == "enterprise" else "transactions"
        expect(dataset.locator("summary")).to_contain_text(f"{source}.csv")
        expect(dataset.get_by_role("region", name=f"Row preview for {source}.csv")).to_contain_text(
            "10.00" if profile == "enterprise" else "10000.00"
        )

        graph_tab = page.get_by_role("tab", name="Graph")
        graph_tab.focus()
        assert graph_tab.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'")
        page.keyboard.press("ArrowRight")
        expect(page.get_by_role("tab", name="Dependency Table")).to_be_focused()
        panel = page.get_by_role("tabpanel", name="Dependency Table")
        panel.get_by_role("searchbox").fill(source)
        expect(panel.locator("[data-dependency-edge]")).to_have_count(1)
        panel.get_by_role("button", name=source, exact=True).press("Enter")
        assert selected_sql(page) == source
        graph_tab.click()

        assert validate(page)["ready"]
        capture(page, f"configuration-{width}x{height}.png")
        if width == 1366:
            dataset_body = page.get_by_role("region", name="Dataset configuration")
            original_page_scroll = page.evaluate("window.scrollY")
            assert dataset_body.evaluate("node => { node.scrollTop = 100; return node.scrollTop; }") > 0
            assert page.evaluate("window.scrollY") == original_page_scroll
            page.get_by_role("button", name="Expand Dataset Mapping").click()
            capture(page, "expanded-dataset-preview-1366x768.png")
            page.get_by_role("button", name="Restore Dataset Mapping").click()
        body = run(page)
        assert body == (DIRECTORY / f"{profile}.json").read_bytes()
        report = json.loads(body)
        panel = page.locator("[data-results]")
        expect(panel).to_contain_text(f"v{report['schema_version']}")
        expect(panel).to_contain_text("Verified")
        panel.get_by_text("Coverage", exact=True).click()
        expect(panel).to_contain_text("Complete")
        panel.get_by_text("Provenance", exact=True).click()
        expect(panel).to_contain_text(report["provenance"]["input_sha256"])
        with page.expect_download() as saved:
            page.get_by_role("button", name="Export JSON").click()
        assert saved.value.path().read_bytes() == body
        panel.evaluate("node => node.scrollTop = 0")
        capture(page, f"report-{width}x{height}.png")
        assert not errors and not off_origin and not failed


def test_upload_mapping_types_replace_remove_and_drop(browser, servers):
    with browser.new_context(viewport={"width": 1366, "height": 768}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/data-debugger")
        editor = page.get_by_role("textbox", name="DuckDB SQL")
        editor.fill("SELECT t.k, m.region FROM transactions t INNER JOIN mappings m ON t.k = m.k")
        expect(page.locator("[data-mapping-count]")).to_have_text("0 / 2 sources mapped")
        expect(page.locator("[data-sources]")).to_contain_text("mappings · Missing mapping")
        limits = page.get_by_text("Upload limits", exact=True)
        limits.click()
        expect(page.get_by_text(re.compile("8 relations · 8 MiB/file · 16 MiB combined · 50,000 total rows · 64 columns/relation"))).to_be_visible()
        limits.click()
        picker = page.locator("[data-files]")
        picker.set_input_files([
            {"name": "sales.csv", "mimeType": "text/csv", "buffer": b"k\nA\n"},
            {"name": "regions.csv", "mimeType": "text/csv", "buffer": b"k,region\nA\n"},
        ])
        cards = page.locator("[data-dataset]")
        expect(cards).to_have_count(2)
        expect(cards.last.locator("[data-file-status]")).to_have_text("Invalid CSV")
        expect(page.get_by_role("button", name="Run Diagnostics")).to_be_disabled()
        cards.last.locator("summary").click()
        expect(cards.last).to_contain_text("Expected 2 fields and found 1. Record 2.")
        cards.last.locator("[data-replace]").set_input_files(
            {"name": "regions-fixed.csv", "mimeType": "text/csv", "buffer": b"k,region\nA,North\n"}
        )
        expect(cards.last.locator("[data-file-status]")).to_have_text("Types require validation")
        cards.first.get_by_label("Map to source relation").select_option("transactions")
        cards.last.get_by_label("Map to source relation").select_option("mappings")
        expect(page.locator("[data-mapping-count]")).to_have_text("2 / 2 sources mapped")
        expect(page.get_by_role("button", name="Validate Configuration")).to_be_disabled()
        for card in (cards.first, cards.last):
            card.get_by_label("Type for k").fill("VARCHAR")
        cards.last.get_by_label("Type for region").fill("DATE")
        failed = validate(page)
        assert failed["issues"][0]["code"] == "invalid_value"
        expect(cards.last.locator("[data-file-status]")).to_have_text("Invalid CSV")
        expect(page.locator("[data-validation]")).to_contain_text("mappings · record 2 · region")
        cards.last.get_by_label("Type for region").fill("VARCHAR")
        cards.last.get_by_label("NULL marker").fill("NULL")
        page.get_by_label("Population completeness").select_option("partial")
        ready = validate(page)
        assert ready["ready"] and ready["ingestion"]["completeness"] == "partial"
        assert ready["ingestion"]["files"][0]["null_marker"] == "NULL"
        cards.last.get_by_role("button", name="Remove regions-fixed.csv").click()
        expect(cards).to_have_count(1)
        expect(page.get_by_role("button", name="Run Diagnostics")).to_be_disabled()
        expect(page.locator("[data-sources]")).to_contain_text("mappings · Missing mapping")

        dropped = page.evaluate_handle("""() => {
          const transfer = new DataTransfer();
          transfer.items.add(new File(['k,region\u005cnA,North\u005cn'], 'dropped.csv', {type: 'text/csv'}));
          return transfer;
        }""")
        page.locator("[data-drop]").dispatch_event("drop", {"dataTransfer": dropped})
        expect(cards).to_have_count(2)
        expect(cards.last.locator("summary")).to_contain_text("dropped.csv")
        expect(cards.last.locator("[data-file-status]")).to_have_text("Types require validation")
        picker.set_input_files({"name": "wrong.txt", "mimeType": "text/plain", "buffer": b"x"})
        expect(page.locator("[data-upload-message]")).to_contain_text(".csv extension")
        picker.set_input_files({"name": "big.csv", "mimeType": "text/csv", "buffer": b"x" * (8 * 1048576 + 1)})
        expect(page.locator("[data-upload-message]")).to_contain_text("8 MiB")
        capture(page, "upload-and-missing-mapping-1366x768.png")


def test_shared_layout_graph_search_selection_and_normal_refresh(browser, servers):
    base = servers["local"]
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        response = page.goto(base + "/data-debugger")
        assert response.headers["cache-control"] == "no-cache"
        load(page)
        asset = page.locator('script[src$="/debugger.js"]').get_attribute("src")
        assert re.search(r"/assets/[0-9a-f]{16}/debugger\.js$", asset)
        assert context.request.get(asset).headers["cache-control"] == "no-cache"
        assert context.request.get(base + "/assets/debugger.js").headers["cache-control"] == "no-cache"
        heights = page.locator(".workspace-actions :is(.button,select):visible").evaluate_all(
            "nodes => [...new Set(nodes.map(node => node.getBoundingClientRect().height))]"
        )
        assert heights == [30]

        for key, dx, dy in [("left", 45, 0), ("right", -45, 0), ("editor", 0, -30), ("findings", 0, 30)]:
            handle = page.locator(f"[data-resize={key}]")
            drag(page, handle, dx, dy)
            handle.press("Home")
            assert handle.get_attribute("aria-valuenow") == handle.get_attribute("aria-valuemin")
        toolbar = page.get_by_role("button", name=re.compile("Layout & Panels"))
        toolbar.click()
        dialog = page.get_by_role("dialog", name="Workspace Layout")
        dialog.get_by_role("button", name="Reset Layout").click()
        dialog.get_by_label("Investigation Settings", exact=True).uncheck()
        expect(page.locator('[data-panel="results"]')).to_be_visible()
        dialog.get_by_label("Dataset Mapping", exact=True).uncheck()
        dialog.get_by_label("Dependency Explorer", exact=True).uncheck()
        assert page.locator(".live-center").is_hidden()
        page.keyboard.press("Escape")
        expect(toolbar).to_be_focused()
        expect(toolbar).to_contain_text("(3 hidden)")
        page.reload(wait_until="networkidle")
        expect(toolbar).to_contain_text("(3 hidden)")
        expect(page.get_by_role("textbox", name="DuckDB SQL")).to_have_text("")
        toolbar.click()
        dialog.get_by_role("button", name="Show all panels").click()
        page.keyboard.press("Escape")
        load(page)
        dependency = page.locator('[data-panel="dependencies"]')
        expect(dependency.get_by_role("button", name=re.compile("Expand"))).to_have_count(1)
        graph = dependency.locator("[data-graph]")
        dependency.get_by_label("Orientation").select_option("TB")
        expect(graph).to_have_attribute("data-orientation", "TB")
        viewport = graph.locator("svg")
        start = viewport.get_attribute("viewBox")
        dependency.get_by_role("button", name="Zoom in").click()
        assert viewport.get_attribute("viewBox") != start
        zoomed = viewport.get_attribute("viewBox")
        graph.press("ArrowDown")
        assert viewport.get_attribute("viewBox") != zoomed
        dependency.get_by_role("button", name="Fit", exact=True).click()
        root_node = graph.locator(".node-root")
        assert root_node.bounding_box()["y"] >= graph.bounding_box()["y"] - 1
        capture(page, "vertical-dependencies-1440x900.png")
        page.get_by_role("button", name="Hide SQL Editor").click()
        dependency.get_by_role("button", name="Expand graph").click()
        expect(dependency.get_by_role("button", name="Restore Dependency Explorer")).to_be_visible()
        graph.focus()
        page.keyboard.press("Control+f")
        search = page.get_by_label("Find SQL")
        expect(search).to_be_focused()
        search.fill("territory")
        assert selected_sql(page) == "territory"
        expect(page.locator(".cm-search output")).to_have_text(re.compile("^1 of "))
        search.press("Enter")
        expect(page.locator(".cm-search output")).to_have_text(re.compile("^2 of "))
        assert page.locator(".cm-content .cm-line").first.evaluate(
            "line => getComputedStyle(line, '::selection').backgroundColor"
        ) == "rgb(54, 84, 122)"
        expect(dependency.get_by_role("button", name="Expand graph")).to_be_visible()
        editor = page.get_by_role("textbox", name="DuckDB SQL")
        editor.fill("-- Synthetic scrolling check\n" * 140 + "SELECT t.k FROM transactions t")
        assert page.locator(".cm-scroller").evaluate("node => { node.scrollTop = node.scrollHeight; return node.scrollTop; }") > 400
        search.fill("Synthetic")
        assert selected_sql(page) == "Synthetic"
        assert page.locator(".cm-scroller").evaluate("node => node.scrollTop") < 400


def test_delayed_validation_run_and_clear_cannot_restore_old_state(browser, servers):
    base = servers["local"]
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(base + "/data-debugger")
        load(page)
        declaration = page.get_by_label("Population completeness")
        held = []
        delayed_validate = "**" + PATH + "validate"
        page.route(delayed_validate, lambda route: held.append(route))
        with page.expect_request(lambda req: req.url.endswith(PATH + "validate")):
            page.get_by_role("button", name="Validate Configuration").click()
        declaration.select_option("partial")
        with page.expect_response(lambda res: res.url.endswith(PATH + "validate")):
            held.pop().fulfill(status=200, json={"ready": True, "issues": [], "ingestion": {"outcome": "accepted"}})
        expect(page.get_by_role("button", name="Run Diagnostics")).to_be_disabled()
        page.unroute(delayed_validate)
        assert validate(page)["ready"]
        run(page)
        declaration.select_option("complete")
        expect(page.locator("[data-status]")).to_have_text("Stale report")
        expect(page.get_by_role("button", name="Export stale JSON")).to_be_disabled()
        page.get_by_role("button", name="View Previous Results").click()
        expect(page.locator("[data-results]")).to_contain_text("Previous diagnostics")
        expect(page.get_by_role("button", name="Export stale JSON")).to_be_enabled()
        assert validate(page)["ready"]
        page.route("**" + PATH + "run", lambda route: held.append(route))
        with page.expect_request(lambda req: req.url.endswith(PATH + "run")):
            page.get_by_role("button", name="Run Diagnostics").click()
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("dialog").get_by_role("button", name="Clear Workspace").click()
        with page.expect_response(lambda res: res.url.endswith(PATH + "run")):
            held.pop().fulfill(status=200, content_type="application/json", body=(DIRECTORY / "generalized.json").read_bytes())
        expect(page.locator("[data-status]")).to_have_text("Empty workspace")
        expect(page.locator(".cm-content")).to_have_text("")
        expect(page.locator("[data-dataset]")).to_have_count(0)
        expect(page.locator("[data-edge-search]")).to_have_value("")
        expect(page.get_by_role("button", name="Export JSON")).to_be_disabled()
        delayed_inspect = "**" + PATH + "inspect"
        page.route(delayed_inspect, lambda route: held.append(route))
        with page.expect_request(lambda req: req.url.endswith(PATH + "inspect")):
            page.locator("[data-files]").set_input_files(
                {"name": "late.csv", "mimeType": "text/csv", "buffer": b"key\nA\n"}
            )
        page.get_by_role("button", name="Remove late.csv").click()
        with page.expect_response(lambda res: res.url.endswith(PATH + "inspect")):
            held.pop().fulfill(status=200, json={"files": [
                {"name": "late.csv", "headers": ["key"], "preview": [["A"]], "rows": 1, "issue": None}
            ]})
        expect(page.locator("[data-dataset]")).to_have_count(0)


def test_raw_duckdb_syntax_navigation_and_public_demo(browser, servers):
    with browser.new_context(viewport={"width": 1366, "height": 768}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/data-debugger")
        editor = page.get_by_role("textbox", name="DuckDB SQL")
        editor.fill("-- 😀\nSELECT * FROM orders WHERE")
        expect(editor.locator(".sql-diagnostic-token")).to_have_text("WHERE")
        page.get_by_role("button", name="Go to SQL location").click()
        assert selected_sql(page) == "WHERE"
        expect(page.get_by_role("button", name="Run Diagnostics")).to_be_disabled()
        editor.fill("SELECT")
        expect(editor.locator(".sql-diagnostic-insertion")).to_have_count(1)
        capture(page, "syntax-diagnostic-1366x768.png")
        editor.fill("SELECT t.k FROM transactions t")
        expect(editor.locator(".sql-diagnostic-insertion")).to_have_count(0)
        editor.fill("\ufeffSELECT * FROM orders WHERE")
        expect(page.locator("[data-sql-issues]")).to_contain_text("Parser failure")
        expect(editor.locator(".sql-diagnostic-token")).to_have_count(0)

        base = servers["public-demo"]
        page.goto(base + "/examples")
        page.locator("article").filter(has_text="Invisible JOIN error").get_by_role("link").click()
        expect(page.locator("[data-results]")).to_contain_text("Stored synthetic report")
        expect(page.locator("[data-results]")).to_contain_text("-10000.00")
        assert not page.locator('input[type="file"]').count()
        assert not page.get_by_role("button", name="Run Diagnostics").count()
        assert editor.evaluate("node => node.contentEditable") == "false"
        assert context.request.post(base + PATH + "run", data={}).status == 404
        capture(page, "public-stored-report-1366x768.png")


def test_debugger_picker_waits_for_module_initialization(browser, servers):
    with browser.new_context() as context:
        page = context.new_page()
        pending_module = []
        page.route("**/debugger.js", lambda route: pending_module.append(route))
        with page.expect_request("**/debugger.js"):
            page.goto(servers["local"] + "/data-debugger", wait_until="commit")
        picker = page.get_by_label("Diagnostic example")
        expect(picker).to_be_disabled()
        assert len(pending_module) == 1
        pending_module[0].continue_()
        expect(picker).to_be_enabled()
        with page.expect_response("**/data-debugger/examples/native") as response:
            picker.select_option("native")
        assert response.value.ok
        expect(picker).to_have_value("")
        expect(page.locator("[data-mapping-count]")).to_have_text("2 / 2 sources mapped")
