from itertools import combinations
import json
import re

from playwright.sync_api import expect

from test_browser import capture
from test_static_live import PARCEL, selected_sql, submit


def live(page, servers):
    assert page.goto(servers["local"] + "/static-xray").ok
    page.get_by_label("SQL example").select_option(label="Parcel scorecard")
    expect(page.locator("[data-lines]")).to_have_text("232 lines")
    return json.loads(submit(page))


def drag(page, handle, dx, dy):
    box = handle.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    before = handle.get_attribute("aria-valuenow")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=8)
    assert handle.get_attribute("aria-valuenow") != before
    page.mouse.up()


def test_direct_resize_and_all_visibility_combinations(browser, servers):
    with browser.new_context(viewport={"width": 1366, "height": 700}) as context:
        page = context.new_page()
        live(page, servers)
        grid = page.locator(".live-grid")
        panels = {"structure": "SQL Structure", "editor": "SQL Editor",
                  "dependencies": "Dependency Explorer", "findings": "Analysis Findings", "details": "Finding Details"}
        for key, dx, dy, panel, length in [
            ("left", 42, 0, "structure", "width"), ("right", -42, 0, "findings", "width"),
            ("editor", 0, 33, "editor", "height"), ("findings", 0, 33, "findings", "height"),
        ]:
            handle = page.locator(f"[data-resize={key}]")
            area = page.locator(f"[data-panel={panel}]")
            before = area.bounding_box()[length]
            drag(page, handle, dx, dy)
            assert area.bounding_box()[length] > before + 10
            if key == "findings":
                handle.press("Home")
                card = area.get_by_role("button", name="Window Order Ties")
                card.scroll_into_view_if_needed()
                button_rect, panel_rect = card.bounding_box(), area.bounding_box()
                assert panel_rect["y"] <= button_rect["y"] < panel_rect["y"] + panel_rect["height"]
            handle.press("End")
            assert handle.get_attribute("aria-valuenow") == handle.get_attribute("aria-valuemax")
        capture(page, "resized-workspace.png")
        toolbar = page.get_by_role("button", name="Layout & Panels")
        toolbar.click()
        dialog = page.get_by_role("dialog", name="Workspace Layout")
        for key, label in [("left", "Structure width"), ("right", "Findings and details width"),
                           ("editor", "Editor height"), ("findings", "Analysis Findings height")]:
            expect(dialog.get_by_role("slider", name=label)).to_have_value(page.locator(f"[data-resize={key}]").get_attribute("aria-valuemax"))
        capture(page, "layout-dialog.png")

        cases = [set(case) for size in range(1, 6) for case in combinations(panels, size)]
        assert len(cases) == 31
        for shown in cases:
            dialog.evaluate("""(dialog, names) => {
                if (!dialog.querySelector('[data-show-all]').disabled) dialog.querySelector('[data-show-all]').click();
                for (const input of dialog.querySelectorAll('[data-layout-options] input')) {
                    if (!names.includes(input.parentElement.textContent.trim())) input.click();
                }
            }""", [panels[key] for key in shown])
            dimensions = grid.evaluate("""grid => {
                const area = grid.getBoundingClientRect();
                const all = [...grid.querySelectorAll('[data-panel], [data-resize]')].filter(node => !node.hidden);
                const rects = all.map(node => node.getBoundingClientRect());
                return {
                    named: all.filter(node => node.dataset.panel).map(node => node.dataset.panel),
                    covered: rects.reduce((n, rect) => n + rect.width * rect.height, 0) / (area.width * area.height),
                    bounded: rects.every(rect => rect.width > 0 && rect.height > 0 && rect.right <= area.right + 1 && rect.bottom <= area.bottom + 1),
                    overlap: rects.some((a, i) => rects.slice(i + 1).some(b =>
                        Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
                        Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1))
                };
            }""")
            assert set(dimensions["named"]) == shown
            assert dimensions["bounded"] and not dimensions["overlap"]
            assert abs(dimensions["covered"] - 1) < .01, (shown, dimensions)
            filename = {frozenset({"details"}): "single-panel.png",
                        frozenset({"structure", "findings", "details"}): "central-space-reclaimed.png",
                        frozenset({"editor", "details"}): "independent-details.png"}.get(frozenset(shown))
            if filename:
                page.keyboard.press("Escape")
                expect(page.locator("[data-selected]")).to_contain_text("CTE: scan_candidates")
                capture(page, filename)
                toolbar.click()
        dialog.get_by_role("button", name="Reset Layout").click()
        expect(dialog.get_by_role("slider", name="Editor height")).to_have_value("54")
        page.keyboard.press("Escape")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


def test_search_selection_and_complete_clear(browser, servers):
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        live(page, servers)
        editor = page.get_by_role("textbox", name="Databricks SQL")
        editor.press("Control+End")
        assert page.locator(".cm-scroller").evaluate("node => { node.scrollTop = node.scrollHeight; return node.scrollTop; }") > 500
        page.get_by_role("button", name="Find", exact=True).click()
        term = page.get_by_label("Find SQL")
        term.fill("scan")
        expect(page.locator(".cm-search output")).to_have_text(re.compile(r"^1 of \d+$"))
        assert selected_sql(page).lower() == "scan"
        page.wait_for_function("() => document.querySelector('.cm-scroller').scrollTop < 500")
        expect(page.locator("[data-status]")).to_have_text("Incomplete")
        capture(page, "active-editor-find.png")
        term.press("Enter")
        expect(page.locator(".cm-search output")).to_have_text(re.compile(r"^2 of \d+$"))
        term.press("Shift+Enter")
        expect(page.locator(".cm-search output")).to_have_text(re.compile(r"^1 of \d+$"))
        page.get_by_label("Regexp").check()
        term.fill("[")
        expect(page.locator(".cm-search output")).to_have_text("Invalid regular expression")
        page.get_by_label("Regexp").uncheck()
        term.fill("text-that-does-not-exist")
        expect(page.locator(".cm-search output")).to_have_text("No matches")
        term.fill("parcel_id")
        page.get_by_label("Replace with").fill("parcel_key")
        page.get_by_role("button", name="Replace", exact=True).click()
        expect(page.locator("[data-status]")).to_have_text("Stale report")
        expect(page.locator("[data-finding-count]")).not_to_be_visible()
        page.get_by_role("button", name="View Previous Results").click()
        expect(page.locator("[data-finding-count]")).to_contain_text("Previous analysis")
        expect(page.locator("[data-selected]")).to_contain_text("Source navigation disabled")
        page.get_by_role("button", name="Replace All", exact=True).click()
        expect(page.locator(".cm-search output")).to_have_text("No matches")
        page.get_by_role("button", name="Close Find").click()
        page.get_by_role("button", name="Expand SQL Editor").click()
        page.get_by_role("button", name="Find", exact=True).click()
        term.fill("SELECT")
        expect(page.locator(".cm-search output")).to_have_text(re.compile(r"^1 of \d+$"))
        page.get_by_role("button", name="Close Find").click()
        editor.press("Control+Home")
        page.wait_for_function("() => document.querySelector('.cm-scroller').scrollTop < 10")
        for expanded in (True, False):
            if not expanded:
                page.get_by_role("button", name="Restore SQL Editor").click()
            text = page.locator(".cm-line").first
            box = text.bounding_box()
            x, y = box["x"] + 6, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 180, y, steps=8)
            assert text.evaluate("node => getComputedStyle(node, '::selection').backgroundColor") == "rgb(54, 84, 122)"
            assert text.evaluate("node => getComputedStyle(node, '::selection').color") == "rgb(244, 248, 255)"
            assert selected_sql(page) or page.evaluate("getSelection().toString()")
            if expanded:
                capture(page, "pointer-held-selection.png")
                page.mouse.wheel(0, 160)
            page.mouse.move(x + 180, y + 42, steps=6)
            page.mouse.up()
            assert "\n" in selected_sql(page)
            editor.press("Shift+ArrowRight")
            editor.press("Control+a")
            assert len(selected_sql(page)) > 4000
        page.get_by_role("tab", name="Dependency Table").click()
        page.get_by_label("Search dependencies").fill("inspected")
        page.get_by_label("Search SQL structure").fill("inspected")
        page.get_by_label("Expected output grain").fill("event_day")
        page.get_by_role("button", name="Filter findings").click()
        page.locator('[data-filter="rule_id"]').select_option("join_fanout")
        page.get_by_role("button", name="Apply", exact=True).click()
        expect(page.locator("[data-active-filters]")).to_contain_text("JOIN Fanout")
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
        assert page.get_by_label("Search dependencies").input_value() == "inspected"
        expect(page.get_by_label("Expected output grain")).to_have_value("event_day")
        expect(page.locator("[data-finding-id]")).to_have_count(1)
        page.get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("dialog").get_by_role("button", name="Clear Workspace").click()
        page.get_by_role("tab", name="Dependency Table").click()
        expect(page.get_by_label("Search dependencies")).to_have_value("")
        expect(page.get_by_label("Search SQL structure")).to_have_value("")
        expect(page.get_by_label("Expected output grain")).to_have_value("")
        expect(page.locator("[data-active-filters]")).to_be_empty()
        expect(page.locator("[data-json]")).to_be_empty()
        expect(page.locator(".graph-edge")).to_have_count(0)
        expect(page.locator("[data-coverage]")).to_be_empty()
        expect(page.locator("[data-selected]")).to_contain_text("Select a scope")
        page.get_by_role("button", name="Find", exact=True).click()
        expect(term).to_have_value("")
        expect(page.get_by_label("Replace with")).to_have_value("")
        assert page.locator(".cm-searchMatch").count() == 0


def test_graph_grouping_navigation_and_statement_diagnostics(browser, servers):
    with browser.new_context(viewport={"width": 1920, "height": 1080}) as context:
        page = context.new_page()
        report = live(page, servers)
        expect(page.locator("[data-selected]")).to_contain_text("CTE: scan_candidates")
        expect(page.locator("[data-selected]")).to_contain_text("Verified source range")
        page.get_by_role("button", name="Expand Finding Details").click()
        expect(page.locator("[data-reading]")).to_contain_text("Verified source range")
        capture(page, "cte-finding-details.png")
        page.keyboard.press("Escape")
        graph = page.locator("[data-graph]")
        for orientation in ("LR", "TB"):
            page.get_by_label("Orientation").select_option(orientation)
            axis = 0 if orientation == "LR" else 1
            assert float(graph.locator("svg").get_attribute("viewBox").split()[axis]) <= 1
            root_node = graph.locator('[data-node-id="s1/root"]')
            assert root_node.evaluate("""n => {
                const a = n.getBoundingClientRect(), b = n.closest('[data-graph]').getBoundingClientRect();
                return a.left < b.right && a.top < b.bottom && a.right > b.left && a.bottom > b.top;
            }""")
        capture(page, "vertical-root.png")
        page.get_by_role("tab", name="Dependency Table").click()
        edges = [edge for statement in report["statements"] for edge in statement["dependencies"]]
        actual = page.locator("[data-dependency-edge]").evaluate_all("nodes => nodes.map(n => JSON.parse(n.dataset.dependencyEdge))")
        expected = [[e["source_id"], e["kind"], e["target_id"], e["alias"]] for e in edges]
        assert sorted(map(str, actual)) == sorted(map(str, expected))
        assert page.locator("[data-edges] tbody th").count() == len({e["source_id"] for e in edges})
        page.get_by_label("Search dependencies").fill("Source Table")
        assert 0 < page.locator("[data-dependency-edge]").count() < 32
        capture(page, "grouped-dependencies.png")
        source = PARCEL.read_text(encoding="utf-8")
        editor = page.get_by_role("textbox", name="Databricks SQL")
        editor.fill(source.replace("\nSELECT\n    sites.*", "\nSELECTs\n    sites.*"))
        assert len(json.loads(submit(page))["findings"]) == 3
        expect(page.locator(".parse-warning")).to_contain_text("Parsing issue in Statement 2")
        expect(page.locator(".parse-warning")).to_contain_text("1 analyzed · 1 unassessed")
        expect(page.locator("[data-structure]")).to_contain_text("Parser failure · Unassessed")
        capture(page, "mixed-parsing.png")
        editor.fill(source)
        page.get_by_label("Expected output grain").fill("event_day")
        assert json.loads(submit(page))["gaps"][0]["code"] == "grain_requires_single_statement"
        expect(page.locator("[data-message]")).to_contain_text("single-statement queries")
        expect(page.locator("[data-findings]")).to_contain_text("Input rejected")
        capture(page, "specific-rejection.png")
        page.get_by_label("Expected output grain").fill("")
        editor.fill("SELECT SUM(amount FROM orders")
        assert json.loads(submit(page))["status"] == "unsupported"
        expect(page.locator(".parse-warning")).to_contain_text("0 analyzed · 1 unassessed")
        editor.fill("SELECT 1 AS test_value")
        assert json.loads(submit(page))["status"] == "completed"
        expect(page.locator("[data-message]")).to_contain_text("Databricks validity and execution still need verification")
