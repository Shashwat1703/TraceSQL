# T012-B-S-UI · Static editor syntax diagnostics

16 December 2026 · Build · Level 3 · Local verification complete, awaiting owner review.

The owner authorized P-25 through P-29 and editor presentation of the existing backend diagnostics. The owner deferred further syntax remediation. The [F3 implementation](t012-b-s-f3-review-remediation.md) still awaits independent verification. The [prior independent findings](t012-b-s-r3-f2-review.md) retain their original disposition.

| Item | Implementation and observed verification |
| --- | --- |
| P-25 | HTML and the compatibility asset path require revalidation. The current asset tree has a content fingerprint in its URL so styles, modules, relative imports and fonts load together. Edge verified the versioned script URL and cache headers. Restart the local application after changing frontend assets to refresh the fingerprint. The owner's earlier cache bypass mitigated P-23 and P-24. Their cause remains unconfirmed. |
| P-26 | Workspace action buttons and selects, panel controls, editor controls and graph actions use the same compact height. Edge measured each top toolbar control at 30 px at 1440×900. |
| P-27 | Ctrl+F from the expanded Dependency Explorer restores the workspace and opens Find, revealing a hidden SQL Editor as needed. The first local run exposed a missing focus hook in the custom search panel. The final run confirmed focus and navigation to the first match. |
| P-28 | The Dependency Explorer header provides one expand/restore control and uses the shared panel layout. Graph zoom, Fit, keyboard panning and selection remain available. |
| P-29 | The example dropdown's prompt is disabled. Selecting the registered example loaded its SQL and returned the control to the prompt. |

## Diagnostic behavior

The workbench uses report codes to distinguish malformed SQL, parser failures and unsupported statements. A verified exact token gets a red wavy underline and a CodeMirror hover tooltip. An insertion boundary gets a red vertical mark and a native tooltip. The report panel also provides keyboard-accessible guidance and verified jumps. A statement-only range allows navigation to the statement as a fallback. Unsupported statements retain a coverage explanation and receive no error mark.

The shared diagnostic adapter and CodeMirror extension compare the normalized submitted SQL's SHA-256 with report provenance, verify the source excerpt, and use UTF-16 editor coordinates. Existing request revision checks run again after source verification. SQL edits and grain changes clear marks, and historical diagnostic jumps are disabled. Report text is rendered as text. Data Debugger can reuse the diagnostic adapter, styling and editor extension when its UI is implemented.

## Verification

- Manually applied the repository [UI verification skill](../.agents/skills/ui-verification/SKILL.md). The final `TRACESQL_TEST_BROWSER=msedge` run of `python -m pytest -q -s tests/frontend` passed **44 tests** in Edge 159.0.4402.55. The Playwright tests used isolated browser contexts and loopback app instances. Compared the captures against the approved `02-static-xray.png` and `03-enterprise-xray.png` references.
- Browser cases exercised actual token and EOF guidance, BOM and newline normalization with non-BMP Unicode, statement fallback, unsupported syntax, grain and SQL edits, disabled historical jumps, mismatched report provenance, delayed responses, the expanded dependency panel, and the example control. Existing tests exercised long and enterprise graphs, source navigation, export byte parity, and public-mode HTTP rejection. The diagnostic browser test checked console errors and off-origin requests.
- `python -m pip check`, a byte-identical `npm run build --prefix frontend` rebuild, installed-wheel smoke and `git diff --check` passed. The in-tree wheel build encountered an existing dist-info directory. A fresh scratch build and install succeeded. The installed smoke verified the packaged assets, fixture, live API, public route registration and parcel oracle.
- The parcel report from the production serializer remains **92,734 bytes**, SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`. Compared 33 engine source and canonical fixture files before and after this task. All hashes matched. Production and feasibility suites were outside this run. The new browser tests are included in the existing managed Chromium CI job, pending its next execution.

### Browser captures

- [Verified token underline and tooltips, 1920×1080](t012-b-s-ui/syntax-token-tooltip-1920x1080.png)
- [Zero-width insertion marker at EOF, 1366×768](t012-b-s-ui/syntax-insertion-1366x768.png)
- [Parser failure, statement fallback and unsupported syntax, 1440×900](t012-b-s-ui/syntax-parser-and-unsupported-1440x900.png)

The captures use synthetic SQL on the live trusted-local workbench. Parser assessments remain bounded by the existing engine coverage and do not establish Databricks execution validity.

## Change scope

Changed the web asset mount, static workbench template and styles, shared editor search, layout and range handling, diagnostic presentation and CodeMirror bundle, frontend regression coverage and CI registration, and lifecycle records. No dependencies or licenses were added. HEAD remains `84cfb5aa285296943f21f15eeea5a04a9ea29a97` with the pre-existing work and this task's changes unstaged.
