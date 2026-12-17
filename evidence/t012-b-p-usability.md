# T012-B-P · SQL Static Analysis usability

14 December 2026 · Build · Owner feedback and local verification

The work started at `84cfb5aa285296943f21f15eeea5a04a9ea29a97` with the intended T012-B working changes present. The owner reviewed six implementation screenshots and reported a 13-category session in the running local application. The owner approved the names **SQL Static Analysis**, **Analysis Findings**, and **Finding Details**.

## Owner acceptance observations

| Category | Owner-reported observation |
| --- | --- |
| Basic SELECT | Unqualified columns produced Incomplete with `unknown_schema`, zero findings and the expected source. |
| LEFT JOIN filtering | The nullable-side filter produced a conditional finding with verification guidance. |
| JOIN Fanout | The SUM concern was conditional. The corresponding fragment highlighted and graph selection synchronized. |
| Division and NULL | Three principal findings appeared. The tested NULLIF, searched CASE and IS NULL controls generated no additional findings. |
| Multiple CTEs | The report had three CTEs, four scopes, two source candidates and the nullable-side filtering finding. Amplification downstream through the CTE chain was not separately detected in this case. |
| Runtime templates | Scalar and relation substitutions remained unresolved, without treating the template as a catalog relation. |
| Source navigation | Exact JOIN navigation was demonstrated. Individual exact and fallback subchecks were not all confirmed. |
| Graph | The owner saw representative projection navigation and found touchpad zoom and table access difficult. The full graph checklist was not independently confirmed. |
| Filters and search | Filtering left the SQL, graph position and other report components intact. Individual structure-search subchecks were unconfirmed. |
| Stale results | Replacing SQL showed the stale warning and did not jump to an incorrect source. Fresh analysis replaced the old report. The separate comment-insertion case was unconfirmed in the owner's session. |
| Invalid SQL and recovery | An unclosed SUM returned Unsupported with `unmodeled_statement_boundary`. Valid SQL ran immediately afterward. |
| Export | The owner downloaded and supplied the enterprise export. The established independent check found schema 1.0, 92,734 bytes and SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`. |
| Overall usability | The workbench was useful for professional validation. The owner requested clearer explanations, consistent terms, adjustable panels and component guidance. |

The session did not establish an engine defect. It recorded the downstream CTE amplification case as a coverage observation. The complete exported-report counts and the original implementation tests are in the [T012-B evidence](t012-b-static-workbench.md).

## Feedback disposition

| Feedback | Disposition |
| --- | --- |
| UX-001, UX-003, UX-014, UX-015, UX-018 | Plain-language coverage groups, technical drill-downs, singular and plural counts, separate unresolved relation count. |
| UX-002, UX-019 | Consolidated structure labels, distinct statement roots, synchronized selection and representative CTE navigation labels. |
| UX-004 through UX-009 | Shared panel controls, layout reset and restoration, keyboard and pointer resizing via sliders, bounded browser-local preferences. |
| UX-010, UX-011 | Component help dialogs and glossary with coverage, source precision and evidence terminology. |
| UX-012 | Deferred to the Document stage. Full searchable user guide and glossary. |
| UX-013 | Deferred to T013-A and later Data Debugger integration. Guided synthetic investigations. |
| UX-016, UX-022 | Draft filter dialog with Apply, Cancel and Reset, active criteria and explicit clearing. |
| UX-017, UX-020, UX-021 | Horizontal and vertical Dagre views, deliberate zoom, keyboard node selection and a searchable Dependency Table tab. |
| UX-023 | A transition notice and persistent banner mark stale reports. Previous results stay hidden until requested and have disabled source navigation. |
| UX-024, UX-025 | Unsupported results and empty workspaces use distinct explanations and preserve technical diagnostics. |
| UX-026 | Confirmation clears the investigation and invalidates requests. Layout remains available separately. |
| UX-027 | Deterministic technical titles, structured plain-language explanations and original evidence details. |

## Implementation boundary

The component dialogs use native modal focus handling. Expanded editor, findings and graph panels reuse mounted workbench nodes. The reading dialog reuses the same report-detail renderer as the embedded panel. The layout stores bounded widths, heights, visibility and graph orientation. Stored preferences contain no investigation data. Historical downloads use the original production JSON and carry a stale filename.

The existing Dagre and CodeMirror assets remain in use. A CTE scope uses the report's verified representative projection where one exists. Exact CTE definition offsets are outside the existing report contract. Static findings retain their original severity, confidence, classifications and limitations.

The configured local and public-demo execution boundaries remain in force. Public containment, hard whole-job deadlines and target-host isolation are outstanding.

## Browser evidence

The repository [UI verification skill](../.agents/skills/ui-verification/SKILL.md) was applied manually with installed Edge. The enterprise flows exercised the three requested dimensions. The focused layout flow also ran at 1366×700, including layout reload, invalid preference recovery, dialog focus restoration, a comment that made the report stale and an outstanding response after Clear Workspace.

The final `TRACESQL_TEST_BROWSER=msedge` run of `python -m pytest -q -s tests/frontend` passed **22 tests in 20.56 seconds** with Edge **159.0.4402.55**. Browser verification used loopback servers and synthetic fixtures.

| Capture | View |
| --- | --- |
| [Desktop](t012-b-p/refined-parcel-1920x1080.png) · [1440×900](t012-b-p/refined-parcel-1440x900.png) · [Laptop](t012-b-p/refined-parcel-1366x768.png) | Live parcel workbench |
| [Expanded SQL Editor](t012-b-p/refined-expanded-editor.png) · [Editor with Dependency Explorer hidden](t012-b-p/refined-editor-reclaimed.png) | Reusable panel layout |
| [Expanded Finding Details](t012-b-p/refined-finding-details.png) · [Expanded Analysis Findings](t012-b-p/refined-expanded-findings.png) | Window Order Ties and findings review |
| [Vertical graph](t012-b-p/refined-vertical-graph.png) · [Dedicated table](t012-b-p/refined-dependency-table.png) | Dependency exploration |
| [Coverage and help](t012-b-p/refined-coverage-help.png) · [Applied filters](t012-b-p/refined-applied-filters.png) | Evidence and presentation |
| [Stale report hidden](t012-b-p/refined-stale-hidden.png) · [Cleared workspace](t012-b-p/refined-cleared.png) | Investigation lifecycle |

Intermediate checks found a scope-tree variable shadowing error and an overlap in the right pane at compact heights. The renderer and grid were corrected. A navigation run intermittently canceled the favicon when switching pages. The regression still verifies the exact favicon by HTTP and checks all other request failures.

The Node dependency inventory, reproducible bundle build, `pip check`, clean wheel build and installed-wheel smoke passed. The installed wheel includes the new presentation modules and verified the 92,734-byte parcel serializer and public mode route restriction. The 265 production and 166 feasibility passes remain the recorded T012-B baseline. No SQL engine sources, canonical exports or report contracts changed in this refinement.

The main changes are the [live template](../src/tracesql/web/templates/static_live.html), [investigation coordinator](../src/tracesql/web/static/static-live.js), [report renderer](../src/tracesql/web/static/static-report.js), [presentation maps](../src/tracesql/web/static/static-language.js), [panel layout](../src/tracesql/web/static/workbench-layout.js), [dependency graph](../src/tracesql/web/static/dependency-graph.js), shared shell and fixture naming, CSS, [Playwright tests](../tests/frontend/test_static_live.py), and lifecycle records.
