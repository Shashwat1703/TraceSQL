import json
from hashlib import sha256
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_browser import REPORTS, VIEWPORTS, capture
from test_debugger_browser import run, validate
from test_debugger_results import open_results
from test_static_live import ORACLE, PARCEL, submit
from tracesql.web.app import SIMPLE_SQL
from tracesql.web.debugger_examples import DIRECTORY


@pytest.fixture
def checked_page(browser, servers):
    with browser.new_context() as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("response", lambda response: errors.append((response.status, response.url)) if response.status >= 400 else None)
        page.on("request", lambda request: errors.append(request.url)
                if not any(request.url.startswith(origin + "/") for origin in servers.values()) else None)
        page.on("requestfailed", lambda request: errors.append((request.failure, request.url))
                if not (request.failure == "net::ERR_ABORTED" and "/brand/favicon.svg" in request.url) else None)
        yield page
        assert not errors


def assert_links(page, base):
    for href in set(page.get_by_role("link").evaluate_all("links => links.map(link => link.href)")):
        parts = urlsplit(href)
        if not href.startswith(base + "/"):
            assert href == "https://github.com/Shashwat1703/TraceSQL"
            continue
        if parts.path == urlsplit(page.url).path and parts.fragment:
            expect(page.locator(f'[id="{parts.fragment}"]')).to_have_count(1)
        else:
            assert page.context.request.get(href).ok, href


def assert_page_width(page):
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert page.locator("header nav").evaluate("nav => nav.scrollWidth === nav.clientWidth")


@pytest.mark.parametrize("size", [*VIEWPORTS, (390, 844), (320, 700)])
@pytest.mark.parametrize("mode", ["local", "public-demo"])
def test_landing_and_library_links_layout_and_keyboard(checked_page, servers, mode, size):
    page, base = checked_page, servers[mode]
    width, height = size
    page.set_viewport_size({"width": width, "height": height})
    assert page.goto(base).ok
    assert_links(page, base)
    hero = page.locator(".hero-copy")
    primary = hero.get_by_role("link").first
    expected = "/static-xray" if mode == "local" else "/static-xray?fixture=completed"
    expect(primary).to_have_attribute("href", base + expected)
    for image in page.locator(".product-preview img").all():
        image.scroll_into_view_if_needed()
        image.evaluate("img => img.decode()")
    page.evaluate("window.scrollTo(0, 0)")
    assert_page_width(page)
    if (mode, width) in {("local", 1920), ("local", 1366), ("local", 390), ("public-demo", 1440)}:
        capture(page, f"{mode}-landing-{width}x{height}.png")
    if mode == "local" and width == 1366:
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        capture(page, "local-landing-scope-1366x768.png")
        page.evaluate("window.scrollTo(0, 0)")

    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()
    page.keyboard.press("Tab")
    expect(primary).to_be_focused()
    assert primary.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'")
    page.keyboard.press("Tab")
    expect(hero.get_by_role("link", name="Explore the examples")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page).to_have_url(base + "/examples")
    expect(page.get_by_role("heading", name="Example Library", level=1)).to_be_visible()
    expect(page.locator("header nav [aria-current=page]")).to_have_text("Examples")
    assert_links(page, base)
    assert_page_width(page)
    if (mode, width) in {("local", 1440), ("public-demo", 1366), ("public-demo", 390)}:
        capture(page, f"{mode}-library-{width}x{height}.png")
    if mode == "local" and width == 1440:
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        capture(page, "local-library-debugger-1440x900.png")
        page.evaluate("window.scrollTo(0, 0)")

    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    jumps = page.get_by_role("navigation", name="Example sections")
    jump = jumps.get_by_role("link", name="Stored static reports")
    page.keyboard.press("Tab")
    if mode == "local":
        expect(jumps.get_by_role("link", name="Static SQL exercises")).to_be_focused()
        page.keyboard.press("Tab")
    expect(jump).to_be_focused()
    page.keyboard.press("Enter")
    expect(page).to_have_url(base + "/examples#static-reports")
    expect(page.get_by_role("heading", name="Stored static reports")).to_be_focused()
    page.keyboard.press("Tab")
    first_report = page.get_by_role("link", name="Open stored report for Projection star")
    expect(first_report).to_be_focused()
    assert first_report.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'")
    page.keyboard.press("Enter")
    expect(page).to_have_url(base + "/static-xray?fixture=completed")
    if mode == "public-demo" and width == 1440:
        capture(page, "product-static-report.png")


def editor_sql(page):
    return page.locator(".cm-editor").evaluate("""async node => {
        const script = document.querySelector('script[src$="/static-live.js"], script[src$="/debugger.js"]');
        const {EditorView} = await import(new URL('./vendor/workbench.js', script.src));
        return EditorView.findFromDOM(node).state.doc.toString();
    }""")


@pytest.mark.parametrize("slug,sql,rule", [
    ("simple", SIMPLE_SQL, "outer_join_null_rejection"),
    ("parcel-scorecard", PARCEL.read_text(encoding="utf-8"), None),
])
def test_live_static_links_load_exact_sql(checked_page, servers, slug, sql, rule):
    page, base = checked_page, servers["local"]
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(base + "/examples")
    page.locator(f'main a[href$="?example={slug}"]').press("Enter")
    expect(page).to_have_url(base + "/static-xray?example=" + slug)
    expect(page.get_by_role("button", name="Analyze SQL")).to_be_enabled()
    assert editor_sql(page) == sql
    assert not page.locator(".cm-content").evaluate("node => node === document.activeElement")
    raw = submit(page)
    expect(page.get_by_role("button", name="Export JSON")).to_be_enabled()
    if rule:
        assert rule in {finding["rule_id"] for finding in json.loads(raw)["findings"]}
        capture(page, "product-static-analysis.png")
    else:
        assert sha256(raw.encode()).hexdigest() == ORACLE


@pytest.mark.parametrize("mode", ["local", "public-demo"])
def test_stored_static_library_links_open_exact_reports(checked_page, servers, mode):
    page, base = checked_page, servers[mode]
    for slug in ("completed", "incomplete", "rejected"):
        page.goto(base + "/examples")
        page.locator(f'main a[href$="?fixture={slug}"]').press("Enter")
        expect(page).to_have_url(base + "/static-xray?fixture=" + slug)
        expect(page.get_by_text("Fixture preview", exact=True).last).to_be_visible()
        assert json.loads(page.locator(".raw-report").text_content()) == json.loads((REPORTS / f"{slug}.json").read_bytes())
    if mode == "public-demo":
        assert not page.context.request.get(base + "/static-xray?example=simple").ok
        assert page.context.request.post(base + "/api/static-xray/analyze", data={}).status == 404


@pytest.mark.parametrize("mode", ["local", "public-demo"])
@pytest.mark.parametrize("slug", ["native", "csv-native", "generalized", "enterprise"])
def test_debugger_library_links_load_exact_inputs_and_reports(checked_page, servers, mode, slug):
    page, base = checked_page, servers[mode]
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(base + "/examples")
    page.locator(f'main a[href$="?example={slug}"]').press("Enter")
    expect(page).to_have_url(base + "/data-debugger?example=" + slug)
    source = "ledger" if slug == "enterprise" else "transactions"
    expect(page.locator("[data-dataset] summary").first).to_contain_text(f"{source}.csv")
    sql_name = "native" if slug == "csv-native" else slug
    assert editor_sql(page) == (DIRECTORY / f"{sql_name}.sql").read_text(encoding="utf-8")
    report = (DIRECTORY / f"{slug}.json").read_bytes()
    if mode == "local":
        assert validate(page)["ready"]
        assert run(page) == report
        if slug == "native":
            workspace = open_results(page)
            workspace.locator("[data-result-pipeline]").get_by_role("button", name="INNER JOIN", exact=False).click()
            capture(page, "product-data-debugger.png")
    else:
        expect(page.locator("[data-results]")).to_contain_text("Stored synthetic report")
        assert not page.locator('input[type="file"]').count()
        assert not page.get_by_role("button", name="Run Diagnostics").count()
        assert page.locator(".cm-content").evaluate("node => node.contentEditable") == "false"
        assert page.context.request.post(base + "/api/data-debugger/run", data={}).status == 404
        with page.expect_download() as download:
            page.get_by_role("button", name="Export JSON").click()
        assert download.value.path().read_bytes() == report
