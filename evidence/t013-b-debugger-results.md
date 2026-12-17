# T013-B · Data Debugger result visualizations

18 December 2026 · Build · Level 3 · Local implementation for owner review

T013-B began at `bf1700517a8dc696205cc8b717399cd8894d743a` with the uncommitted T013-A workspace and evidence already present. The owner asked for the approved comparator and generalized result views using the existing report contracts. The result explorer opens from **View Results**, so the configuration and database inputs stay available through **View Configuration**. [T013-A workspace verification](t013-a-debugger-frontend.md)

## Evidence shown

| Area | Implementation |
| --- | --- |
| CTEs and checkpoints | The shared keyboard-accessible graph displays report scope relationships in input-to-output order. Scope controls, graph selection, checkpoint table and selected details use stable IDs. A current report can jump into the shared CodeMirror editor using an exact excerpt and the verified SQL digest. Previous reports retain the submitted SQL snapshot and disable the jump. |
| Population changes | Incoming counts come from the exact retained predecessor checkpoint or original native population. JOIN compares incoming left rows with joined output and shows right-input evidence separately. Grouped output displays groups separately from row-count changes. A checkpoint descriptor can remain visible when its population evidence was withheld. |
| JOIN and WHERE | Match bins count incoming rows by their number of partners. Zero-partner rows, multiple matches, per-key partner evidence and left/right NULL counts use the report. LEFT JOIN text identifies preservation of unmatched left rows. Predicate outcomes show TRUE retained and FALSE or UNKNOWN removed. |
| Keys and contributions | The native key table can search and filter the retained per-key evidence. Generalized evidence shows before/after occurrences where attribution is available, with local omission counts. Retained totals use exact decimal arithmetic over complete final group detail and identify NULL aggregates. The comparator waterfall requires known, reconciled endpoints and key deltas, with a display cap of 12 key changes. The reconciliation tables cover all retained rows and distinguish absent values, NULL and zero. |
| Grain, baseline and SQL | Separate tabs show original result rows and types, grain outcomes and reference differences, retained or comparator contributions, predicate outcomes, original and generated SQL, and coverage and provenance. A budget-reduced report can still show its verified baseline count. Its omitted baseline rows stay unavailable. |
| Workspace safety | Result tabs use the shared keyboard controls. The shared graph supplies focus, zoom, Fit and keyboard panning. Escape and View Configuration return to the mounted workspace. Ctrl+F from current results restores the shared editor Find panel. Stale reports are hidden until requested, and Clear Workspace removes the explorer's retained state and evidence. The original JSON remains the export payload. |

All figures describe the supplied snapshot, report coverage and declared population. Public demo uses the existing stored synthetic reports. The task changes presentation and browser tests. The native and generalized execution and containment boundaries retain their T013-A disposition.

## Verified scenarios

- **Enterprise generalized v1.3** reports 22 retained checkpoints and a verified three-row output. The mapped LEFT JOIN has 6 input rows, 7 output rows, two unmatched incoming rows and one extra row from multiple matches. The posted WHERE retains six rows, removes one FALSE row and reports zero UNKNOWN rows. Complete retained group contributions sum to 15.00 over non-NULL amounts, with one separate NULL aggregate. The output satisfies the three-column grain. Changing the grain to quarter reproduces a violation with three occurrences of Q1.
- **Native v1.1 and CSV-native v1.2** reconcile a 35,000.00 reference to a 25,000.00 observed total. The exact steps are +10,000.00 for T001, −20,000.00 for T002 and 0.00 for T003. The verified row count remains 3 across the JOIN while distinct tracked keys fall from 3 to 2.
- **Reduced evidence** uses engine-generated reports with checkpoint selection and report byte limits. The Playwright route only replaces the response transport for these cases. It verifies that withheld predecessor counts remain unavailable and omission notices remain visible. A byte-reduced report still shows the verified count of three output rows and no fabricated baseline table.
- **Cross-workspace checks** exercise browser focus, report and configuration toggling, stale result retrieval, Clear Workspace, exact source navigation, keyboard tabs, editor Find and byte-for-byte JSON exports. The suite continues to cover Static Analysis layout, report and syntax requirements.

## Captures

| Viewport | Visual evidence |
| --- | --- |
| 1920×1080 | [Generalized CTE explorer, JOIN and baseline](t013-b/generalized-checkpoints-1920x1080.png) |
| 1440×900 | [CSV-native comparator waterfall](t013-b/comparator-waterfall-1440x900.png) · [Public stored generalized report](t013-b/public-synthetic-results-1440x900.png) |
| 1366×768 | [Native comparator waterfall](t013-b/comparator-waterfall-1366x768.png) · [Partial checkpoint evidence](t013-b/partial-checkpoint-report-1366x768.png) · [Grain violation](t013-b/grain-violation-1366x768.png) |

The repository [UI verification skill](../.agents/skills/ui-verification/SKILL.md) was manually applied with Edge **159.0.4402.55** and isolated loopback contexts. The captures use approved synthetic data at native CSS viewport sizes. Replacing a stored example initially closed the results view. Early assertions also matched duplicate baseline text, included a hidden toolbar control in height measurements and checked focus styling before keyboard input. The final checks keep the active result view on public example replacement, scope baseline assertions to the status badge, measure rendered controls and exercise actual keyboard focus.

The targeted result suite ran **5 tests in 31.41 s** with screenshot capture. The complete frontend suite ran **65 tests in 116.13 s**. Production and feasibility verification ran **604 tests in 126.63 s**. All passed. `pip check`, `git diff --check`, exact viewport-size checks and the check for diffs in engine sources and original static fixtures passed. The Git index is empty.

T013-C records the subsequent authorized development checkpoint. Owner acceptance remains deferred. [Checkpoint record](t013-checkpoint.md)
