import json
import re

from playwright.sync_api import expect

from test_browser import capture
from test_static_live import PATH, selected_sql, selection_start, submit


def test_diagnostic_token_tooltip_and_stale_guard(browser, servers):
    with browser.new_context(viewport={"width": 1920, "height": 1080}) as context:
        page = context.new_page()
        errors = []
        requests = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        base = servers["local"]
        page.goto(base + "/static-xray")
        editor = page.locator(".cm-content")
        marked = editor.locator(".sql-diagnostic-token")
        editor.fill("\ufeffSELECT '😀';\r\nSELECT * orders")
        report = json.loads(submit(page))
        gap = report["statements"][1]["gaps"][0]
        assert gap["fragment"]["precision"] == "exact_token"
        expect(marked).to_have_text(gap["fragment"]["sql"])
        assert marked.evaluate("(node) => getComputedStyle(node).textDecorationStyle") == "wavy"
        marked.hover()
        tooltip = page.get_by_role("tooltip")
        expect(tooltip).to_contain_text(gap["detail"])
        expect(tooltip).to_contain_text(gap["guidance"])
        capture(page, "syntax-token-tooltip-1920x1080.png")
        page.get_by_role("button", name="Go to token").click()
        assert selected_sql(page) == "orders"
        assert selection_start(page) == gap["fragment"]["start"] + 2
        page.locator("#expected-grain").fill("region")
        expect(marked).to_have_count(0)
        expect(tooltip).to_have_count(0)
        page.get_by_role("button", name="View Previous Results").click()
        expect(page.get_by_role("button", name="Go to token")).to_be_disabled()
        expect(page.locator("[data-location]")).to_contain_text("stale")
        assert not errors and all(url.startswith(base + "/") for url in requests)


def test_insertion_parser_failure_and_unsupported_syntax(browser, servers):
    with browser.new_context(viewport={"width": 1366, "height": 768}) as context:
        page = context.new_page()
        page.goto(servers["local"] + "/static-xray")
        editor = page.locator(".cm-content")
        marker = editor.locator(".sql-diagnostic-insertion")
        editor.fill("SELECT")
        gap = json.loads(submit(page))["statements"][0]["gaps"][0]
        assert gap["fragment"]["start"] == gap["fragment"]["end"] == len("SELECT")
        expect(marker).to_have_attribute("title", re.compile("Supply a projection"))
        expect(editor.locator(".cm-line")).to_have_text("SELECT")
        page.get_by_role("button", name="Go to insertion point").click()
        assert selected_sql(page) == "" and selection_start(page) == len("SELECT")
        capture(page, "syntax-insertion-1366x768.png")

        page.set_viewport_size({"width": 1440, "height": 900})
        editor.fill("SELEC * FROM orders; CREATE TABLE example (x INT)")
        report = json.loads(submit(page))
        assert report["statements"][0]["gaps"][0]["category"] == "parser_failure"
        expect(page.locator('[data-diagnostic="parser_failure"]')).to_contain_text("Parser failure · Statement 1")
        expect(page.locator('[data-diagnostic="unsupported_syntax"]')).to_contain_text("Unsupported syntax · Statement 2")
        expect(editor.locator(".sql-diagnostic-token, .sql-diagnostic-insertion")).to_have_count(0)
        page.get_by_role("button", name="Go to statement").click()
        assert selected_sql(page) == "SELEC * FROM orders"
        expect(page.locator("[data-location]")).to_contain_text("No exact syntax-error position")
        capture(page, "syntax-parser-and-unsupported-1440x900.png")


def test_mismatched_diagnostic_source_never_marks_editor(browser, servers):
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(servers["local"] + "/static-xray")
        editor = page.locator(".cm-content")
        editor.fill("SELECT * orders")
        saved = submit(page)
        expect(editor.locator(".sql-diagnostic-token")).to_have_count(1)
        editor.fill("SELECT 1; SELECT * orders")
        expect(editor.locator(".sql-diagnostic-token")).to_have_count(0)
        page.route("**" + PATH, lambda request: request.fulfill(status=200, body=saved))
        submit(page)
        expect(page.locator("[data-status]")).to_have_text("Unsupported")
        expect(editor.locator(".sql-diagnostic-token")).to_have_count(0)
        expect(page.get_by_role("button", name="Go to token")).to_have_count(0)


def test_panel_find_controls_and_versioned_assets(browser, servers):
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        response = page.goto(servers["local"] + "/static-xray")
        assert response.headers["cache-control"] == "no-cache"
        script = page.locator('script[src$="/static-live.js"]').get_attribute("src")
        assert re.search(r"/assets/[0-9a-f]{16}/static-live\.js$", script)
        assert context.request.get(script).headers["cache-control"] == "no-cache"
        assert context.request.get(servers["local"] + "/assets/static-live.js").headers["cache-control"] == "no-cache"
        example = page.get_by_label("SQL example")
        assert example.locator('option[value=""]').evaluate("option => option.disabled && option.selected")
        example.select_option(label="Sales by territory")
        expect(page.locator(".cm-content")).to_contain_text("total_sales")
        expect(example).to_have_value("")
        toolbar_heights = page.locator(".workspace-actions .button, #live-example").evaluate_all(
            "controls => [...new Set(controls.map(control => control.getBoundingClientRect().height))]"
        )
        assert toolbar_heights == [30]
        dependency = page.locator('[data-panel="dependencies"]')
        expect(dependency.get_by_role("button", name=re.compile("Expand"))).to_have_count(1)
        page.get_by_role("button", name="Hide SQL Editor").click()
        dependency.get_by_role("button", name="Expand graph").click()
        dependency.locator("[data-graph]").focus()
        page.keyboard.press("Control+f")
        expect(page.get_by_role("textbox", name="Find SQL")).to_be_focused()
        expect(dependency.get_by_role("button", name="Expand graph")).to_be_visible()
        page.get_by_role("textbox", name="Find SQL").fill("territory")
        assert selected_sql(page) == "territory"
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
