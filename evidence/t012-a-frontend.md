# T012-A — Shared frontend foundation

14 December 2026 · Build · Level 2 · Local verification

Git reported a clean `main` at `a25ea15394cb6e040d37bce5487c353469df8e27`, matching the local `origin/main` tracking reference. The owner supplied the approved baseline of 265 production and 166 feasibility tests. The combined run observed 431 passes. The owner reviewed all five browser screenshots and approved the shared frontend foundation.

## Implementation

- FastAPI 0.135.1, Jinja2 3.1.6 and Uvicorn 0.41.0 are an optional web extra. Jinja renders the pages and escapes report text. CSS and two small JavaScript modules provide the shared design and interactions. The browser suite uses the separate Playwright 1.58.0 extra.
- Routes serve Landing, Static X-Ray, Data Debugger, Examples and Documentation. Navigation shares one brand component, the configured mode label and the actual repository link. The launcher binds to `127.0.0.1`. Both mode configurations serve read-only content.
- The two workbenches share panels for SQL, scopes, dependencies, findings, checkpoints and selected evidence. Panels and bottom tabs scroll independently. Keyboard-operated collapse controls and one selection store per workbench support cross-panel selection. The dependency container displays real edges as a table.
- Adapters read Static v1.0, Native v1.1, CSV-native v1.2 and Generalized v1.3. They preserve coded status, coverage, gaps, provenance, attribution and evidence categories. Native and generalized checkpoint adapters preserve zero and unavailable values. The browser renders the existing completed, incomplete and rejected static exports. The wheel packages the same exports from their canonical source directory.
- The SVG mark, dark and light lockups, and favicon share one symbol geometry and two terminal nodes. Inter Semibold is used for the wordmark. Inter and JetBrains Mono Latin and Latin Extended WOFF2 subsets were sourced from the respective Fontsource Variable packages at 5.2.8 and served locally. The SIL Open Font Licenses ship alongside the assets.
- Exact static sources use half-open offsets in normalized Unicode code points. The client helper checks the excerpt and converts valid offsets to UTF-16 in the normalized buffer. Mapping to an unnormalized live editor buffer remains future integration.

## Browser verification

The nine approved reference files were inspected in their supplied formats. The landing and workbench captures were compared with references 01–07 for typography, navigation, panel organization and evidence presentation. References 08 and 09 governed the mark. The captures use HTML from the running application and existing fixture data.

The owner reviewed the five captures below and approved the shared frontend foundation. Playwright drove Edge 159.0.4402.55 against loopback FastAPI servers at 1920×1080, 1440×900 and 1366×768. Checks covered all five routes, active navigation, home link, GitHub destination, mode labels, assets and local fonts, fixture links and selector, report JSON parity, coverage and provenance, selection, independent scrolling, keyboard focus, evidence tabs and panel collapse. Browser checks observed zero unexpected console errors, request failures, off-origin page requests or horizontal page overflow in the tested flows. Public-demo checks found no upload control or writable route in the exercised endpoints.

| Capture | Evidence |
| --- | --- |
| [Landing](t012-a/landing-1920x1080.png) | 1920×1080, shared navigation and stored-report preview |
| [Completed Static X-Ray](t012-a/static-completed-1440x900.png) | 1440×900, source relation, dependency and keyboard-selected structural finding |
| [Incomplete Static X-Ray](t012-a/static-incomplete-1366x768.png) | 1366×768, partial coverage, unresolved dependency and retained structural finding |
| [Data Debugger](t012-a/debugger-1366x768.png) | 1366×768, shared shell and unavailable dataset and diagnostic controls |
| [Brand rasterization](t012-a/brand-actual-size.png) | Mark and favicon at actual CSS sizes of 16, 24, 32 and 48 pixels |

The [UI verification skill](../.agents/skills/ui-verification/SKILL.md) was created and applied manually for reference comparison, local browser flows, focus, report parity, network checks and captures.

## Commands and outcomes

| Check | Observed result |
| --- | --- |
| `tracesql-web --port 8013` | Bound to loopback. HTTP 200 for all five routes and the SVG favicon. |
| `python -m pytest -q -s tests/frontend` with `TRACESQL_TEST_BROWSER=msedge` | 14 passed in 24.93 seconds, including nine browser cases and five adapter cases. Edge 159.0.4402.55 was selected without an explicit executable path. |
| `python -m pytest -q tests/production tests/feasibility` | 431 passed in 65.26 seconds in one combined run. |
| `python -m pip check` | No broken requirements found. |
| `python -m pip_audit --no-deps --disable-pip -r <resolved-web-runtime-pins>` | No known vulnerabilities found for the 16 resolved runtime packages checked. |
| `python -m pip wheel --no-deps --no-build-isolation` and isolated target install | The wheel built and loaded the app, static assets and all three canonical fixture payloads. |
| `git diff --check` and no-index whitespace check for new text files | No whitespace errors. Frozen engine sources, report contracts and canonical fixture payloads had no Git diff. |

The sandboxed terminal could not launch Edge or reach a server in a separate terminal session. The successful browser and launcher runs used scoped terminal execution and loopback listeners. The first browser pass stopped after three tests because the resource-limit text locator omitted the badge glyph. The final assertion checked the coded state and verified its label. The first wheel build encountered stale output in the existing build directory. The successful wheel check used a clean scratch source copy. A separate attempt to install Playwright Chromium failed because `cdn.playwright.dev` could not resolve in the local network. Local Chromium provisioning remains unverified. The committed CI job explicitly provisions and selects managed Chromium, and its result remains pending until Actions executes.

## Changed files and remaining scope

[Web package](../src/tracesql/web), [dependency and package configuration](../pyproject.toml), [frontend tests](../tests/frontend), the [UI verification skill](../.agents/skills/ui-verification/SKILL.md) and the captures above are the implementation and verification files. [README](../README.md), [Project State](../PROJECT_STATE.md), [Tasks](../TASKS.md), [Handoff](../HANDOFF.md), the [Evidence Pack](../EVIDENCE_PACK.md) and the [capability log](capability-log.md) record startup and Build progress.

Live analysis, editor integration, graph visualization, dataset mapping, uploads and diagnostic runs are outside T012-A. The native report adapters were tested at the presentation boundary. The rendered investigation previews are the three static payloads. Public worker containment, hard whole-job deadlines and target-host isolation remain shipping gates.

## Owner-approved deferred improvements

Carry these items into subsequent frontend tasks. They were not part of the approved T012-A implementation and remain unimplemented.

- Interactive dependency graph and complete editor integration.
- Human-readable scope labels while retaining stable internal IDs.
- Prominent explanations for coverage gaps.
- A richer signature demonstration on the landing page.
- Better workbench space utilization.
- Precise terminology for business-key evidence.
