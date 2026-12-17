# T012-B-F · SQL Static Analysis owner acceptance

15 December 2026 · Build · Level 3

This refinement began at `84cfb5aa285296943f21f15eeea5a04a9ea29a97` with the uncommitted T012-B and T012-B-P implementation and evidence present. The owner reported a second manual session covering 11 functional categories, followed by seven malformed SQL cases and four valid controls. The observations below distinguish owner reports from local reproduction. Owner media is external to this evidence record.

| ID | Owner observation and local disposition |
| --- | --- |
| P-01 | An earlier capture retained the Dependency Table search. The owner later reported that clearing worked. Edge reproduced the retained value `inspected` before the fix. Clear now resets that field explicitly, alongside other investigation state. |
| P-02 | A selected finding showed generic navigation instructions. Both details views now derive their wording from the same verified-range resolution. Exact and representative locations, regenerated fragments and historical navigation have distinct labels. |
| P-03 | The previous finding count was visible while results were hidden. The count now follows visibility and is labelled Previous analysis when shown. |
| P-04 | The owner accepted filtered finding selection. The existing behavior was preserved. |
| P-05 | Further simplification of Finding Details was deferred after the owner found the existing explanation understandable. |
| P-06 | Further panel header compaction was deferred. |
| P-07 | The owner confirmed Graph Fit works. Fit remains a separate action from the readable initial root view. |
| P-08 | The owner initially missed the existing restoration control. Layout & Panels now shows the hidden count, offers Show all panels and explains restoration after a header Hide action. |
| P-09 | Named CTEs now use the existing scope kind to show `CTE: name` in cards and both detail views. |
| P-10 | Edge reproduced the direct Structure boundary drag leaving its width at 226.09 px. The original layout exposed only dialog sliders. Four pointer-capturing, keyboard-operable separators now share the sliders' bounded dimensions. |
| P-11 | The owner observed highlighting without first-match navigation. A CodeMirror search panel uses its query, cursor and command APIs for first match, navigation, options and replacement. |
| P-12 | The owner reported white selection during a drag. CodeMirror's injected selection theme uses an important native-selection rule, which overrode the workbench's first CSS correction. The editor-scoped palette now covers native and drawn selection. |
| P-13 | The owner observed Finding Details disappearing when Findings was hidden. Each flex panel now has independent visibility and fills its side column when alone. |
| P-14 | The owner confirmed that hiding both central panels left unused space. The column wrapper now collapses when both panels are hidden. The equivalent behavior applies to every column and lone panel. |
| P-15 | Visibility options and dimension sliders now have separate fieldsets, aligned labels and values, and inactive controls for unavailable boundaries. |
| P-16 | The owner confirmed normal graph interaction but needed to pan up after switching to Vertical. The readable initial frame now starts from the root side in both orientations. |
| P-17 | The table groups originating queries by stable ID and their dependencies by relationship type. The parcel report still renders all 32 individual edge controls, including distinct statement roots. |
| P-18 | The confirmed filter workflow retains its actions with Reset and Apply labels. |
| P-19 | The stale toolbar uses the primary Analyze SQL action and a separate previous-results control. |
| P-20 | Changing the second SELECT to SELECTs produced an Incomplete report with three retained findings. The workbench now calls out Statement 2's parsing issue and shows one analyzed and one unassessed statement. |
| P-21 | Three owner-reported malformed SQL acceptances were reproduced with the existing engine. They remain open high-priority release blockers below. |
| P-22 | The parcel's `event_day` declaration returned `grain_requires_single_statement`, which now has a specific user action. Rejected and wholly unassessed reports have distinct empty states. Completed explains the remaining Databricks validity and execution verification. |

The owner confirmed Layout persistence and Reset Layout. These remain separate from Clear Workspace. Comprehensive documentation (UX-012) and guided investigations (UX-013) remain deferred.

## Open backend release blockers

| Blocker | Synthetic SQL | Owner-reported and locally reproduced result |
| --- | --- | --- |
| P-21A | `SELECT * orders` | Completed, zero findings, zero source candidates |
| P-21B | `SELECT FROM orders` | Completed, zero findings, one source candidate |
| P-21C | `SELECT * FROM orders JOIN customers ON` | Completed, one SELECT Star finding, two source candidates |

The other malformed probes (`SELEC * FROM orders`, `SELECT * FROM`, `SELECT * FROM orders WHERE`, `SELECT SUM(amount FROM orders`) returned Unsupported. All four valid controls returned Completed (`SELECT 1 AS test_value;`, `SELECT 100 total_sales;`, `SELECT * FROM orders;`, `SELECT COUNT(*) FROM orders;`). Eight of eleven outcomes met expectations. Investigation of parser permissiveness, malformed AST structures and bounded engine validation is deferred until the dedicated backend stage after the Data Debugger frontend. These are release blockers even when the frontend suite passes.

## Changed files and boundaries

The main changes are the [live template](../src/tracesql/web/templates/static_live.html), [workspace layout](../src/tracesql/web/static/workbench-layout.js), [CSS](../src/tracesql/web/static/static-live.css), [editor search](../src/tracesql/web/static/editor-search.js), [interaction coordinator](../src/tracesql/web/static/static-live.js), [report presentation](../src/tracesql/web/static/static-report.js), [terminology](../src/tracesql/web/static/static-language.js), [dependency graph](../src/tracesql/web/static/dependency-graph.js), [vendor exports](../frontend/vendor.mjs) and [browser regressions](../tests/frontend/test_owner_acceptance.py). The search bundle uses the existing dependency versions and licenses.

The frontend uses report metadata to describe parsing issues. It does not validate SQL grammar or infer unsupported error positions. The native and static engines, report contracts, canonical exports and local/public route boundary remain untouched. The canonical parcel report is 92,734 bytes with SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`.

## Local verification

The repository [UI verification skill](../.agents/skills/ui-verification/SKILL.md) was applied manually using loopback servers and Edge 159.0.4402.55. The focused Edge run passed **3 tests in 22.65 seconds**. It used 1920×1080, 1440×900 and constrained 1366×700 viewports. The geometry check verified that all 31 non-empty visibility combinations fill the available area without panel overlap. The interaction tests used direct pointer movement on every separator, compared keyboard bounds to the sliders, and exercised retained selection, editor search, replacement, source navigation, grouping and parsing presentation.

The final `TRACESQL_TEST_BROWSER=msedge` run of `python -m pytest -q -s tests/frontend` passed **25 tests in 67.74 seconds**, including the 1366×768 regression viewport. A final check exercised scrolling to a finding at the minimum panel height. The full production and feasibility suites were not repeated locally. The earlier T012-B baseline is 431 engine tests.

The initial selection check exposed CodeMirror's native selection styling override. After the palette correction, the pointer-held capture confirmed light selected text on blue. A subsequent test setup used an expression string with Playwright's wait function and was blocked by the existing Content Security Policy. The final test uses a function and positions the scroll with the editor scroller before entering the query.

The Node dependency inventory and `pip check` passed. The vendor bundle rebuilt byte for byte from the revised entry point. A clean wheel installed and exposed all workbench assets and licenses, reproduced the parcel fingerprint, and registered the analysis route only in local mode. The T012-B baseline of 265 production and 166 feasibility passes was carried forward. Git confirmed that engine sources, test suites and canonical fixtures in that scope had no changes.

| Browser capture | Evidence |
| --- | --- |
| [Directly resized](t012-b-f/resized-workspace.png) · [Aligned layout dialog](t012-b-f/layout-dialog.png) | Layout and controls at 1366×700 |
| [Independent Finding Details](t012-b-f/independent-details.png) · [Both center panels hidden](t012-b-f/central-space-reclaimed.png) · [Single panel](t012-b-f/single-panel.png) | Actual panel redistribution at 1366×700 |
| [Active editor Find](t012-b-f/active-editor-find.png) · [Pointer-held selection](t012-b-f/pointer-held-selection.png) | Search and selection at 1440×900 |
| [Vertical root region](t012-b-f/vertical-root.png) · [Grouped Dependency Table](t012-b-f/grouped-dependencies.png) | Dependency presentation at 1920×1080 |
| [Named CTE and exact navigation](t012-b-f/cte-finding-details.png) | Expanded Finding Details at 1920×1080 |
| [Mixed parsing](t012-b-f/mixed-parsing.png) · [Specific rejection](t012-b-f/specific-rejection.png) | Engine-backed presentation at 1920×1080 |
