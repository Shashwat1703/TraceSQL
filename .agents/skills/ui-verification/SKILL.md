---
name: ui-verification
description: Verify TraceSQL frontend changes in the running loopback application using approved visual references, keyboard flows, report data and targeted browser tests.
---

# Verify the TraceSQL interface

1. Read the project instructions and the applicable report contracts. Use the project virtual environment to install the `web`, `browser` and `dev` extras. Start `tracesql-web --port 8000` from the checkout and open `http://127.0.0.1:8000`. Use an isolated browser context and synthetic or approved fixture data.
2. Select the browser with `TRACESQL_TEST_BROWSER`. Set it to `msedge` to use an installed local Microsoft Edge, or `chromium` to use the Playwright-managed Chromium browser. The default is `chromium`. CI explicitly selects Chromium and installs it with `python -m playwright install chromium`. No browser fallback is automatic. The production web/browser dependency pins are declared in `pyproject.toml`. CI separately installs `.[web,browser,dev]`, downloads Playwright Chromium, and runs both frontend suites. Run the focused suite locally with `$env:TRACESQL_TEST_BROWSER = "msedge"; python -m pytest -q tests/frontend` on Windows. It launches its own loopback servers. Record the actual browser and version.
3. Exercise affected routes through their real navigation and controls. Compare the running interface to the approved reference images using their actual file extensions. Review the same workbench with simple and dense evidence when matching fixtures are available. Use viewport sizes 1920×1080, 1440×900 and 1366×768. Check page overflow, independent panel scrolling and legibility.
4. Start with the keyboard. Verify skip navigation, focus visibility, logical focus order, tab arrow keys and the controls that open panels or select evidence. Inspect browser console errors, uncaught exceptions, failed requests and unexpected off-origin network traffic.
5. Compare rendered statuses, counts, gap codes, provenance and evidence labels to the underlying report JSON. Exercise empty and limited states. Mark stored previews clearly. For source jumps, verify that normalized code-point spans match the excerpt before converting to UTF-16 editor offsets.
6. Save representative captures at their native CSS viewport sizes. For the current automated flows, set `TRACESQL_UI_SCREENSHOTS` to an existing output directory. Record the route, viewport, fixture and evidence demonstrated by each capture. Use only approved public-safe material.
7. Run relevant regressions and repository checks, record exact outcomes and failures, and link evidence in the task record. Record manual invocation or observed activation explicitly.
