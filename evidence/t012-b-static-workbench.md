# T012-B · Functional Static SQL X-Ray

The owner's subsequent manual review, approved names and UX-001 through UX-027 are recorded in the [T012-B-P refinement evidence](t012-b-p-usability.md).

14 December 2026 · Build · Level 3 · Local verification

The starting working tree was clean at `84cfb5aa285296943f21f15eeea5a04a9ea29a97` on `main`. The approved T012-A checkpoint passed [GitHub Actions run 49154494513](https://github.com/Shashwat1703/TraceSQL/actions/runs/49154494513).

## Integration and execution boundary

- The live Jinja workbench uses the shared shell, tabs, selection store and visual system. The fixture URLs still show stored previews. Ordinary and enterprise investigations use the same live page.
- FastAPI admits JSON only from a matching loopback Origin and peer in local mode. The adapter checks the declared length and caps streamed bytes at 222,208 before JSON decoding. The engine validates grain and the 32 KiB SQL budget and applies its existing parser and report budgets. The launcher binds to `127.0.0.1` with proxy header processing disabled.
- Admitted requests call `tracesql.static.analyze()` in the server thread pool. The HTTP response and download use the production `Report.to_json()` string. Request errors use a separate coded JSON response without echoing input. Caller SQL is rendered through text nodes or the editor, and the live route supplies a per-page nonce for CodeMirror styles.
- The public-demo application has no live analysis route. The workbench performs structural analysis locally and makes no catalog or database connections. Public worker isolation and a hard whole-job timeout remain shipping gates.
- CodeMirror modules are pinned in [the frontend lockfile](../frontend/package-lock.json). The direct versions include view 6.39.16, state 6.5.4, SQL 6.10.0, search 6.6.0, language 6.12.1 and commands 6.10.2. Dagre 1.1.8 lays out the report's directed relationships. esbuild 0.27.3 builds the local bundle. The served runtime packages include their [MIT notices](../src/tracesql/web/static/vendor/LICENSES.txt).

## Investigation evidence

The [hand-labelled enterprise oracle](../tests/production/test_static_enterprise.py) supplied expected CTE relationships, finding types and sources. Live requests reproduced 232 SQL lines, nine catalog relation candidates, 15 CTEs, 21 scopes, 32 edges, seven findings, six exact finding ranges and one fallback. The report was **incomplete** with an opaque policy relation and additional coverage gaps. HTTP results and downloads matched the direct serializer byte for byte at **92,734 bytes**, SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`.

A synthetic wildcard query produced a projection-star finding. A subsequent constant projection produced no findings. The longer checked-in chain yielded 51 scopes and 54 edges. Browser checks compared its node IDs against the report and verified unique positions, including the unresolved input. Graph arrows point from consumer to dependency, selected scopes highlight their incident edges, and the keyboard-operable table preserves every relationship.

Exact selection uses the documented code-point range and verifies the source excerpt before converting to UTF-16. The browser exercised a non-BMP character before two repeated comparisons involving a quoted identifier and an opaque relation template. It checked both selected SQL and distinct UTF-16 starting positions. The parcel `not_in_null` finding selected a labelled scope fallback. Edited SQL or grain visibly marks retained results stale and disables report-based source selection. A delayed earlier response could not replace a newer result.

## Verification

- Edge 159.0.4402.55 ran the full frontend suite at 1920×1080, 1440×900 and 1366×768. The run covered fresh analysis, details and filters, keyboard selection and graph controls, overflow, report parity, export, HTML-like SQL, invalid input, stale and delayed responses, and live-route restrictions. The inspected flows had no unexpected console errors or off-origin requests.
- `python -m pytest -q tests/production tests/feasibility` passed **431** in 65.05 s, consisting of 265 production and 166 feasibility tests. The configured Edge run of `python -m pytest -q -s tests/frontend` passed **21** in 38.62 s, for **452** total. An additional focused rerun checked the strengthened UTF-16 position assertion.
- The initial browser run found a line-count discrepancy. The editor counted the terminal empty buffer line, while the source fixture contains 232 lines. The status count now describes the source without removing the final newline. Later test failures exposed a missing unresolved node in the test's long-chain expectation, a Playwright request that serialized a string as valid JSON, and an event-loop conflict in the stream test. The checks now compare graph IDs including unresolved targets, send raw malformed bytes, and run the streaming coroutine in its own thread.
- The Node dependency inventory resolved, and `npm ci --offline` plus `npm run build` reproduced the bundle byte for byte. The Python dependency check, clean wheel build and installed-wheel smoke passed. The wheel loaded the local assets, licenses and full parcel SQL, reproduced the oracle, and kept the public live endpoint absent.
- The repository [UI verification](../.agents/skills/ui-verification/SKILL.md) and [SQL golden-verification](../.agents/skills/sql-golden-verification/SKILL.md) skills were applied manually for browser checks and the existing independently labelled SQL oracle. The UI was compared with the supplied `02-static-xray.png` and `03-enterprise-xray.png` references.
- Git whitespace checks passed. The frozen SQL engine sources, contracts and canonical report fixtures matched the starting commit. CI is configured to run the new workbench tests with managed Chromium after an authorized push.

## Browser captures

| Capture | View |
| --- | --- |
| [Simple investigation](t012-b/live-simple-1440x900.png) | Live projection-star finding and dependency |
| [Enterprise desktop](t012-b/live-parcel-1920x1080.png) | Full fixture loaded with incomplete analysis and seven findings |
| [Enterprise 1440×900](t012-b/live-parcel-1440x900.png) | Intermediate viewport |
| [Enterprise laptop](t012-b/live-parcel-1366x768.png) | Scrollable SQL, graph and findings |
| [Verified source navigation](t012-b/live-verified-navigation.png) | Null-rejection clause and matching scope and graph selection |
| [Coverage and unresolved inputs](t012-b/live-coverage.png) | Coverage gaps and scope fallback |
| [Expanded graph](t012-b/live-graph-expanded.png) | Full dependency layout with selected scope and incident edges |

## Files and limits

The main changes are the [HTTP adapter](../src/tracesql/web/static_api.py), [web routes](../src/tracesql/web/app.py), [live template](../src/tracesql/web/templates/static_live.html), [interaction module](../src/tracesql/web/static/static-live.js), [report view](../src/tracesql/web/static/static-report.js), [graph](../src/tracesql/web/static/dependency-graph.js), [stylesheet](../src/tracesql/web/static/static-live.css), [bundle source](../frontend), [integration tests](../tests/frontend/test_static_live.py), workflow, package data configuration and project records.

Syntax highlighting uses the CodeMirror SQL lexer with backtick support. The analyzer remains authoritative for Databricks parsing. Large graphs may need pan, zoom, expansion or the table to read all labels. Static findings have the report's stated evidence limits. This checkpoint awaits owner review.
