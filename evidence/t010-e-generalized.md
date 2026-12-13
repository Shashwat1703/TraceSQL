# T010-E · Production generalized SQL diagnosis

Level 3 Build record · 13 December 2026 · Trusted-local DuckDB

The owner approved bounded production promotion of the T010-D planner. The production package now supports v1.3 generalized diagnostics through typed snapshots, validated CSV and a local CLI. The original native comparator workflow and static X-Ray remain available.

## T010-D checkpoint

The index started empty and the working tree contained the intended four modified project records and five new feasibility and evidence files. All nine paths matched T010-D. The pre-commit combined suite passed **249 tests in 40.32 s**. Staged whitespace verification passed. Commit `0283fdefcafa51ee8704cc4e3119f1c6b8c713b8` (`test: verify generalized SQL diagnostic planner feasibility`) was pushed to the authorized `origin/main`.

The exact SHA completed GitHub Actions successfully, including **166 feasibility tests in 11.51 s**, **83 production tests in 5.20 s**, dependency validation and CLI smoke. This remote run verified T010-D. [GitHub Actions](https://github.com/Shashwat1703/TraceSQL/actions/runs/49089142111)

## Architecture and promotion decisions

| Boundary | Production implementation |
| --- | --- |
| Admission and binding | `planner_sql.py` limits text, tokens and depth, admits the enumerated grammar, uses SQLGlot scopes on an ASCII-folded discovery copy, and binds source schemas and column positions against the typed catalog. Original identifiers and AST remain available for schema spelling and SQL rendering. |
| Logical planning and sibling generation | `planner_queries.py` assigns scope and checkpoint IDs, records required predecessors and emits only active scopes with the upstream CTE closure required by each query. Source, right input, JOIN prefix, WHERE, pre-aggregation and output are distinct nodes. Pre-aggregation consumes an already verified population. |
| Execution and independent verification | `planner_execute.py` registers a private typed snapshot and reads the original, siblings and original again. `planner_verify.py` checks exact schemas and bags, reconstructs same-type JOINs and three-valued WHERE from input rows, and rolls up retained DECIMAL contributions in a high-precision local context. |
| Presentation | `planner_report.py` assembles stable evidence and resource omission indicators within the shared report envelope. `planner_grain.py` checks the verified output against the caller's declared grain and optional typed reference population. |
| Public entry points | `generalized.py` exposes `run_generalized` and `run_csv_generalized`. `diagnose_cli.py` maps a local JSON manifest into the existing typed CSV validator. The static CLI loads generalized dependencies only for `diagnose`. |

Production imports no feasibility code. The prototype's baseline preservation and dependency-pruned sibling design carried forward. The new adapter reuses immutable snapshot validation and fingerprinting, the existing CSV reader, native identifier quoting and SQL clause checks, native typed rows and shared JSON encoding, and the native exact contribution summation. The general verifier needs full JOIN row-bag reconstruction and successive multiplicities. The existing native single-JOIN signed reconciliation remains the reference-backed path.

Checkpoint selection limits displayed detail. Every active dependency still executes and verifies. An admitted but unused CTE appears in the structural graph and generates no checkpoint. Generalized DISTINCT execution was deferred, including T010-D's upstream-only experiment. Unsupported syntax fails closed and a locally unsupported CTE reports its scope ID when binding identifies it. The release profile remains a DuckDB subset with no runtime LLM.

## Measured behavior

### Enterprise query

The independently authored six-CTE fixture uses seven ledger events, six product flags and two approvals. The independently labelled query and its renamed variant exercised the production adapter. Oracle SQL ran on separate DuckDB tables, and every generated sibling matched the corresponding hand-labelled typed schema and row bag. The final reference used a flat join and approval EXISTS.

| Checkpoint | Verified result |
| --- | --- |
| Ledger → posted | **7 → 6**. L5 is filtered out. |
| Product map and approval branches | Catalog **6**, eligible **1**. |
| Mapped LEFT JOIN | **6 → 7**. L1 becomes repeated. L4 and L7 retain NULL right fields. |
| Permitted INNER JOIN | **7 → 6**. L2 is eliminated and L1 stays repeated. |
| Filtered WHERE | **6 → 3**, with **3 TRUE**, **1 FALSE**, and **2 UNKNOWN**. L4 and L7 drop, and L1 returns to one occurrence. |
| Final result by quarter, entity and product | **(Q1, E1, P1, 10.00)**, **(Q1, E1, P3, 5.00)** and **(Q1, E1, P5, NULL)**. Grain is satisfied. Exact retained key–group amounts are tied to L1, L3 and L6. |

The fixture produced **22** planned checkpoints and **20** sibling queries. A local observation reported **40,777 bytes** for all details and **15,491 bytes** when displaying two JOINs and the final result. The subset emitted two sibling SQL strings and still ran all 20 siblings. The independent execution spy also checked that selection left the sibling list identical. End-to-end observations of **119.55 ms** and **75.73 ms** are two local samples and do not establish a selection speedup.

### Multiplicity, grain and comparison

The two-JOIN control reproduced the T010-D LEFT/INNER lookalikes, including separate NULL join-key and NULL business-key effects. The occurrence control observed **1 → 2 (+1)**, **2 → 5 (+3)**, **3 → 1 (−2)**, **2 → 0 (−2)**, **2 → 2 (0)** and a NULL bucket **2 → 4 (+2)**. A dropped key remained unavailable after a later alias reused its name. Right inputs are verification populations.

The grain suite reproduced a correct **25.00** total with duplicate combinations, a unique grain over an incorrect **18.00** total, and an additional cohort dimension with no observed duplicate grain. Other controls covered a missing output dimension, both NULL policies, and a declared DATE/VARCHAR reference with a provenance hash. Relative to that reference the output lacked the expected `absent` group and had an additional NULL dimension. In the retained arithmetic test, zero had a value state, the all-NULL group had a NULL state, and the absent group had no retained entry. Empty sources and filtered populations produced an empty grouped row bag with its typed schema intact.

Grouped aggregation uses exact DECIMAL output. The DATE and DECIMAL equality control reproduced **99999999999999999999999999999999999.11**. Generalized signed numerical discrepancy reconciliation is deferred. A production comparator needs an independently verified contract for compatible populations, group bindings and measure semantics across scope transitions. V1.3 carries verified retained numerical evidence and signed occurrence changes. The v1.1/v1.2 native comparison path still supplies signed numerical discrepancies for the synthetic sales investigation.

### Identifier and CSV controls

The production binder passed mixed-case physical, CTE and column references, quoted ASCII names with spaces, and an explicit CTE output alias list. It preserved `Shown ID` and `Display Name` in a separate DuckDB oracle check. Folding touched only discovery identifiers. Collision, bad alias, later CTE and unsupported Unicode lookalikes failed closed. An ASCII `K` could not bind to a registered Kelvin-sign name. The supported profile admits quoted printable ASCII names without dots.

The manifest example runs the actual CLI using the typed transaction and mapping CSV fixtures. Its output has two date groups, **20,000.00** and **5,000.00**, accepted file provenance and a matching typed snapshot digest. CLI and Python JSON matched byte for byte. A malformed second file yielded no snapshot execution. A tampered accepted snapshot failed its identity check, and a valid CSV dataset exceeding a tighter execution budget recorded accepted ingestion and rejected execution. [Runnable interface and report contract](../docs/guides/generalized-diagnostics.md)

## Verification, budgets and safety boundary

The engine uses one DuckDB thread, a 64 MiB buffer-manager limit, an empty temporary directory setting with maximum temp storage set to zero in SQL, disabled external access, disabled extension auto-loading and auto-install, and locked configuration. The actual pinned engine reported the thread, memory and temporary settings. A separate bounded local probe with a 1 ms `max_execution_time` returned an `InterruptException`. The production setting defaults to 2,000 ms per statement. This is cooperative engine interruption. Production memory and hard job deadlines require a separately supervised process with OS controls. [DuckDB limits](https://duckdb.org/docs/current/operations_manual/limits) · [DuckDB execution settings](https://duckdb.org/docs/current/configuration/pragmas)

Default budgets are eight CTEs, three JOINs per scope, 48 generated queries, 128 KiB generated SQL, 1,000 source rows, 2,000 rows per read, and 12,000 cumulative retained rows. Configured SQL/token/depth, width and text bounds apply before planning or execution as appropriate. The report-wide allowance caps key, grain and contribution details at 256 items, with independent count summaries and omission flags. The byte cap defaults to 256 KiB. A 4 KiB configured cap retained baseline verification and the snapshot digest with an explicit omitted-sections indicator. A small, independently verified nine-CTE, four-JOIN fixture passed with overrides to those two defaults. Default admission remains conservative.

Five SQL mutations changed join kind, multiplicity, a flag at the same row count, a logical type, or an aggregate. All failed production verification even when their stages were hidden from selected output. A baseline fault control recorded both executions of the exact original text, changed the second fetch and observed a baseline mismatch. An actual DECIMAL range overflow was reported as a structured engine failure without the data values in its error record. Resource rejections and invalid or unsupported shapes have distinct structured outcomes.

The initial production import exposed an indentation error while extracting the verifier, then a local dictionary named `bound` shadowed the budget check. Both were corrected before fixture verification. Initial integration expectations treated a per-date CSV query as a single total and used an unqualified static column. The fixture dates establish two rows. The static compatibility test uses a qualified column that the approved analyzer can bind. The SQL, production baseline and static rules were preserved. The first offline wheel attempt encountered a Windows temporary path failure. A retry in the same build directory encountered its leftover dist-info. Building a fresh copy of the package inputs under short, ignored workspace scratch succeeded.

The repository SQL golden-verification skill was read and manually applied. Independent fixture expectations and SQL references came from the T010-D golden cases and added typed production controls. The work used PowerShell, Git, GitHub CLI, Python, pytest, SQLGlot, DuckDB, pip and official DuckDB documentation. Actual model and reasoning settings were not owner-confirmed.

| Local verification | Observed result |
| --- | --- |
| `python -m pytest -q tests/production/test_generalized.py tests/production/test_generalized_csv.py` | **61 passed in 4.15 s**, exit 0 |
| `python -m pytest -q tests/production` | **144 passed in 8.38 s**, exit 0 |
| `python -m pytest -q tests/feasibility` | **166 passed in 11.05 s**, exit 0 |
| `python -m pytest -q tests/feasibility tests/production` | **310 passed in 49.69 s**, exit 0 |
| `python -m pip check` | No broken requirements, exit 0 |
| Offline wheel and installation | Built the v0.1.0 wheel from fresh package inputs with no network or build isolation and installed it to ignored scratch. |
| CLI smoke from the installed wheel | Generalized CSV exited 0 with v1.3 and two verified rows. Ordinary static SQL exited 0 with v1.0. Incomplete and enterprise static fixtures exited 3 with v1.0. Static analysis did not import DuckDB. |
| Compatibility | Static, native and CSV-native reports serialized as versions 1.0, 1.1 and 1.2. The historical feasibility files, existing adapter implementations, packaging configuration and CI configuration matched the T010-D checkpoint. |

## Files and handoff

The new production modules are `generalized.py`, `diagnose_cli.py`, and `planner_sql.py`, `planner_queries.py`, `planner_execute.py`, `planner_verify.py`, `planner_report.py`, `planner_grain.py`, and `planner_limits.py`. The CLI dispatcher changed in `cli.py`. Production goldens are in `test_generalized.py` and `test_generalized_csv.py`. The example pairs `sales.sql` with `sales.json`. This report, the public guide, README, handoff and lifecycle records document the work. T010-E remains unstaged and awaits owner review. A separately supervised worker is the next dependency for a hard job deadline or a broader execution trust boundary.
