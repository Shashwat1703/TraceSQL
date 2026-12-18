import json
import os
from pathlib import Path
import re

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "examples/static/reports"
VIEWPORTS = [(1920, 1080), (1440, 900), (1366, 768)]


def capture(page, filename):
    directory = os.environ.get("TRACESQL_UI_SCREENSHOTS")
    if directory:
        page.evaluate("document.fonts.ready")
        page.screenshot(path=Path(directory) / filename, scale="css", animations="disabled")


@pytest.mark.parametrize("size", VIEWPORTS)
def test_navigation_brand_assets_and_page_bounds(browser, servers, size):
    base = servers["local"]
    width, height = size
    with browser.new_context(viewport={"width": width, "height": height}) as context:
        page = context.new_page()
        errors, responses, requests, failed = [], [], [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("response", lambda response: responses.append((response.status, response.url)))
        page.on("request", lambda request: requests.append(request.url))
        page.on("requestfailed", lambda request: failed.append((request.url, request.failure)))
        assert page.goto(base).ok
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#main")).to_be_focused()
        page.reload()

        def assert_shell():
            brand = page.get_by_role("link", name="TraceSQL", exact=True)
            expect(brand).to_be_visible()
            image = brand.locator("img")
            image.evaluate("""img => Promise.race([
                img.decode(),
                new Promise((_, reject) => setTimeout(() => reject(Error("Logo decode timeout")), 5000))
            ])""")
            assert image.evaluate("(image) => image.complete && image.naturalWidth > 0")
            expect(page.get_by_role("banner").get_by_text("Local mode", exact=True)).to_be_visible()
            expect(page.get_by_role("link", name="GitHub", exact=True)).to_have_attribute(
                "href", "https://github.com/Shashwat1703/TraceSQL"
            )
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            assert page.locator("body").evaluate("el => getComputedStyle(el).fontFamily.startsWith('Inter')")
            assert page.evaluate("""async () => {
                const fonts = await document.fonts.load('600 14px Inter', 'TraceSQL');
                const mono = await document.fonts.load('400 13px "JetBrains Mono"', 'SELECT');
                return fonts.length > 0 && mono.length > 0;
            }""")

        assert_shell()
        if size == (1920, 1080):
            capture(page, "landing-1920x1080.png")
        for name, heading, path in (
            ("SQL Static Analysis", "SQL Static Analysis", "/static-xray"),
            ("Data Debugger", "Data Debugger", "/data-debugger"),
            ("Examples", "Example Library", "/examples"),
            ("Documentation", "Documentation", "/documentation"),
        ):
            link = page.get_by_role("navigation").get_by_role("link", name=name, exact=True)
            link.click()
            expect(page).to_have_url(base + path)
            expect(link).to_have_attribute("aria-current", "page")
            expect(page.get_by_role("heading", name=heading, exact=True, level=1)).to_be_visible()
            assert_shell()
            if size == (1366, 768) and name == "Data Debugger":
                capture(page, "debugger-1366x768.png")

        page.get_by_role("link", name="TraceSQL", exact=True).click()
        expect(page).to_have_url(base + "/")
        favicon = page.locator('link[rel="icon"]').get_attribute("href")
        image = context.request.get(favicon)
        assert image.ok and image.headers["content-type"] == "image/svg+xml"
        assert '<circle' in image.text()
        assert not errors
        # Chromium may cancel an in-flight favicon when the next page opens.
        # The independent request above still verifies that exact asset.
        assert not [request for request in failed if request != (favicon, "net::ERR_ABORTED")]
        assert all(status < 400 for status, _ in responses)
        assert all(url.startswith(base + "/") for url in requests)


@pytest.mark.parametrize("size", VIEWPORTS)
def test_fixture_workbench_keyboard_selection_and_scrolling(browser, servers, size):
    base = servers["local"]
    width, height = size
    with browser.new_context(viewport={"width": width, "height": height}) as context:
        page = context.new_page()
        errors, failed = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("requestfailed", lambda request: failed.append(request.url))
        assert page.goto(base + "/examples").ok
        page.locator("article").filter(has_text="Projection star").get_by_role("link").click()

        for slug in ("completed", "incomplete", "rejected"):
            if slug != "completed":
                page.get_by_label("Fixture preview").select_option(slug)
                page.get_by_role("button", name="Open", exact=True).click()
            expect(page).to_have_url(base + f"/static-xray?fixture={slug}")
            expect(page.get_by_text("Fixture preview", exact=True).last).to_be_visible()
            raw = json.loads((REPORTS / f"{slug}.json").read_text(encoding="utf-8"))
            expect(page.locator(f'.report-strip [data-state="{raw["status"]}"]')).to_be_visible()
            expect(page.locator(".finding")).to_have_count(len(raw["findings"]))
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            for finding in raw["findings"]:
                card = page.locator(".finding").filter(has_text=finding["consequence"])
                expect(card.locator(".fragment")).to_have_text(finding["fragment"]["sql"])
                expect(card.locator("[data-state]")).to_have_attribute("data-state", finding["evidence"])

            dependency = page.get_by_role("tab", name="Dependencies")
            dependency.focus()
            assert dependency.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'")
            page.keyboard.press("ArrowRight")
            coverage = page.get_by_role("tab", name="Coverage")
            expect(coverage).to_be_focused()
            expect(coverage).to_have_attribute("aria-selected", "true")
            body = page.get_by_role("tabpanel", name="Coverage")
            for field, value in raw["coverage"].items():
                row = body.get_by_role("row").filter(has=page.get_by_role(
                    "rowheader", name=field.replace("_", " ").capitalize(), exact=True
                ))
                expect(row.locator("[data-state]")).to_have_attribute("data-state", value)
            for gap in raw["gaps"]:
                expect(body.get_by_text(gap["code"], exact=True).first).to_be_visible()
            assert body.evaluate("el => el.scrollHeight > el.clientHeight")
            original_scroll = page.evaluate("window.scrollY")
            assert body.evaluate("el => { el.scrollTop = 160; return el.scrollTop; }") > 0
            assert page.evaluate("window.scrollY") == original_scroll

            page.keyboard.press("ArrowRight")
            provenance = page.get_by_role("tab", name="Provenance")
            expect(provenance).to_be_focused()
            panel = page.get_by_role("tabpanel", name="Provenance")
            expect(panel.get_by_text(raw["provenance"]["profile"], exact=True)).to_be_visible()
            if raw["provenance"]["input_sha256"]:
                expect(panel.get_by_text(raw["provenance"]["input_sha256"], exact=True)).to_be_visible()
            page.keyboard.press("End")
            report = page.get_by_role("tab", name="Report JSON")
            expect(report).to_be_focused()
            assert json.loads(page.locator(".raw-report").inner_text()) == raw
            page.keyboard.press("Home")
            expect(dependency).to_be_focused()
            expect(dependency).to_have_attribute("aria-selected", "true")

            if raw["findings"]:
                first = raw["findings"][0]
                control = page.locator(".finding .select-row").first
                control.focus()
                page.keyboard.press("Enter")
                expect(control).to_have_attribute("aria-pressed", "true")
                assert page.locator(f'[data-select-id="{first["scope_id"]}"][data-related]').count() > 0
                expect(page.get_by_text(first["verification"], exact=True)).to_be_visible()
                if slug == "completed" and size == (1440, 900):
                    page.mouse.move(0, 0)
                    capture(page, "static-completed-1440x900.png")
                if slug == "incomplete" and size == (1366, 768):
                    page.mouse.move(0, 0)
                    capture(page, "static-incomplete-1366x768.png")
                page.keyboard.press("Enter")
                expect(control).to_have_attribute("aria-pressed", "false")
                expect(page.get_by_text("Nothing selected")).to_be_visible()
                scope = page.locator("#structure-body").get_by_role("button", name=first["scope_id"], exact=True)
                scope.focus()
                page.keyboard.press("Enter")
                expect(scope).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#selected-body").get_by_role("heading", name=first["scope_id"])).to_be_visible()
            else:
                expect(page.locator('[data-state="resource_limit"]')).to_contain_text("Resource limit exceeded")

            toggle = page.get_by_role("button", name="Toggle SQL Structure")
            toggle.focus()
            page.keyboard.press("Space")
            expect(toggle).to_have_attribute("aria-expanded", "false")
            expect(page.locator("#structure-body")).not_to_be_visible()
            page.keyboard.press("Space")
            expect(page.locator("#structure-body")).to_be_visible()
        assert not errors
        assert not failed


def test_public_demo_mode_has_only_read_only_previews(browser, servers):
    base = servers["public-demo"]
    with browser.new_context() as context:
        page = context.new_page()
        assert page.goto(base + "/data-debugger").ok
        expect(page.get_by_text("Public demo mode", exact=True)).to_be_visible()
        expect(page.get_by_text(re.compile("uploads and diagnostic runs are unavailable"))).to_be_visible()
        assert not page.locator('input[type="file"]').count()
        for route in ("/static-xray", "/data-debugger", "/api/jobs"):
            assert context.request.post(base + route).status in (404, 405)
        assert context.request.get(base + "/static-xray?fixture=unknown").status == 404


def test_brand_geometry_and_native_size_rasterization(browser, servers):
    with browser.new_context(viewport={"width": 640, "height": 280}) as context:
        page = context.new_page()
        base = servers["local"]
        page.goto(base + "/documentation")
        metrics = page.evaluate("""async () => {
            const files = ['logo-mark.svg', 'favicon.svg', 'logo-dark.svg', 'logo-light.svg'];
            const urls = files.map(name => '/assets/brand/' + name);
            const documents = await Promise.all(urls.map(async url =>
                new DOMParser().parseFromString(await (await fetch(url)).text(), 'image/svg+xml')));
            const marks = documents.map(doc => doc.querySelector('[data-logo-mark]').innerHTML);
            const board = document.createElement('div');
            board.setAttribute('data-brand-board', '');
            const shadow = board.attachShadow({mode: 'open'});
            const heading = document.createElement('div');
            heading.textContent = 'TraceSQL · Actual-size symbol and favicon previews';
            heading.style.cssText = 'padding:24px;background:#161d27;color:#e2e8f0;font:14px Inter,sans-serif';
            shadow.append(heading);
            document.querySelector('main').replaceChildren(board);
            const rows = [];
            for (const url of urls.slice(0, 2)) {
                const row = document.createElement('div');
                row.style.cssText = 'display:flex;align-items:flex-end;gap:24px;padding:8px 24px;background:#0f1117';
                shadow.append(row);
                for (const size of [16, 24, 32, 48]) {
                    const group = document.createElement('div');
                    group.style.cssText = 'display:grid;justify-items:center;gap:4px;width:60px';
                    row.append(group);
                    const img = new Image(size, size);
                    img.src = url;
                    await img.decode();
                    group.append(img, Object.assign(document.createElement('span'), {textContent: size + ' px'}));
                    const canvas = document.createElement('canvas');
                    canvas.width = canvas.height = size;
                    const ctx = canvas.getContext('2d');
                    ctx.drawImage(img, 0, 0, size, size);
                    const pixels = ctx.getImageData(0, 0, size, size).data;
                    let blue = 0, teal = 0;
                    for (let i = 0; i < pixels.length; i += 4) {
                        const [r, g, b, a] = pixels.subarray(i, i + 4);
                        if (a > 70 && b - g > 45 && g > r) blue++;
                        if (a > 70 && g - r > 70 && g > b) teal++;
                    }
                    rows.push({width: img.getBoundingClientRect().width, size, blue, teal});
                }
            }
            return {consistent: marks.every(mark => mark === marks[0]), rows};
        }""")
        assert metrics["consistent"]
        for row in metrics["rows"]:
            assert row["width"] == row["size"]
            assert row["blue"] >= 10 and row["teal"] >= 6, row
        directory = os.environ.get("TRACESQL_UI_SCREENSHOTS")
        if directory:
            page.locator("[data-brand-board]").screenshot(path=Path(directory) / "brand-actual-size.png", scale="css")


def test_source_navigation_offsets_use_normalized_code_points(browser, servers):
    with browser.new_context() as context:
        page = context.new_page()
        page.goto(servers["local"])
        result = page.evaluate("""async () => {
            const { sourceRange } = await import('/assets/selection.js');
            const input = '\\uFEFFSELECT \\u{1F600}\\r\\nabc';
            return [sourceRange(input, {start: 9, end: 12, sql: 'abc'}),
                    sourceRange(input, {start: 9, end: 12, sql: 'wrong'}),
                    sourceRange(input, {sql: 'abc', precision: 'regenerated'})];
        }""")
        assert result == [{"start": 10, "end": 13}, None, None]

@pytest.mark.parametrize("mode,width", [("local", 1920), ("local", 1366), ("public-demo", 1440), ("public-demo", 390)])
def test_user_guide_navigation_and_layout(browser, servers, mode, width):
    base = servers[mode]
    with browser.new_context(viewport={"width": width, "height": 900}) as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        assert page.goto(base).ok
        page.get_by_role("link", name="Documentation", exact=True).click()
        guide = page.locator(".user-guide")
        expect(guide.get_by_role("heading", name="Documentation")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        jump = guide.get_by_role("link", name="Guided investigations")
        jump.focus()
        jump.press("Enter")
        assert page.url.endswith("#practice")
        expect(guide.get_by_role("heading", name="Guided investigations")).to_be_visible()
        for anchor in guide.get_by_role("link").all():
            href = anchor.get_attribute("href")
            if href.startswith("#"):
                assert page.locator(href).count() == 1
            elif href.startswith(base + "/"):
                assert context.request.get(href).ok, href
            else:
                assert href.rsplit("/", 1)[-1] in {"static-xray.md", "data-debugger.md"}
                assert (ROOT / "docs/guides" / href.rsplit("/", 1)[-1]).is_file()
        for name, selector in [
            ("Invisible JOIN error", "[data-example='native']"),
            ("Enterprise CTE investigation", "[data-example='enterprise']"),
        ]:
            page.goto(base + "/documentation")
            guide.get_by_role("link", name=name).click()
            expect(page.locator(selector)).to_be_visible()
            if mode == "public-demo":
                expect(page.get_by_role("button", name="View Results", exact=True)).to_be_enabled()
                assert page.locator("input[type=file]").count() == 0
        page.goto(base + "/documentation")
        expect(guide.get_by_role("link", name="Parcel scorecard", exact=True)).to_have_count(1 if mode == "local" else 0)
        assert not errors
        capture(page, f"user-guide-{mode}-{width}.png")
