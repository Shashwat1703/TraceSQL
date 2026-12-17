# T012-B-S · Cross-engine structural correctness

15 December 2026 · Level 3 · Local Build remediation. **P-21A, P-21B and P-21C corrected pending independent verification.** HEAD at entry was `84cfb5aa285296943f21f15eeea5a04a9ea29a97`. Git showed 18 modified tracked files, 51 untracked files and an empty index. The pending workbench implementation and acceptance artifacts were present. This task used synthetic inputs and local DuckDB only.

## Reproduction before editing

The owner reported eight expected outcomes and three misleading completions across eleven selected cases. A production API and CLI probe reproduced those outcomes in Python 3.13.17 with installed SQLGlot 30.40.0. The three statements each had complete parse and scope-graph coverage and no gaps. The following table gives token *types*, the material parsed structure and the regenerated SQL. Each identifier's spelling appears in its input. [Original acceptance record](t012-b-f-owner-acceptance.md)

| Original SQL | Databricks and DuckDB token types | SQLGlot result | Before-fix static report |
| --- | --- | --- | --- |
| `SELECT * orders` | SELECT STAR VAR | Both produce SELECT with one Alias(Star, Identifier(orders)). Both generate `SELECT * AS orders`. The alias and its source position survive, while regeneration supplies AS. | Completed, 0 findings, 0 relations. The analyzer accepted the SELECT tree. Its projection-star rule did not match the aliased expression. |
| `SELECT FROM orders` | SELECT FROM VAR | Both produce SELECT with no projection expressions and a FROM table named orders. Regeneration preserves `SELECT FROM orders`. | Completed, 0 findings, 1 relation. Scope discovery could bind the source and there was no nonempty-projection check. |
| `SELECT * FROM orders JOIN customers ON` | SELECT STAR FROM VAR JOIN VAR ON | The Databricks join contains Boolean(true) and regenerates with `ON TRUE`. DuckDB mode constructs a CROSS join and regenerates with `CROSS JOIN customers`. | Completed, 1 select_star finding, 2 relations. The explicit ON was consumed before either fallback. Scope/rule evaluation saw a normal join. |

For P-21C, parsing the same text with the final ON removed produced an equal AST in **each** dialect. A post-parse inspection cannot distinguish those two submissions. The production analyzer needed evidence from the point at which the parser requested the predicate.

Databricks documents a nonempty projection list with distinct named-expression and star alternatives, including qualified stars and exclusions. Its JOIN criteria can be omitted. An explicit ON introduces a Boolean expression. These checks use the documented syntax and local parser evidence. No Databricks warehouse execution was performed. [SELECT list](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-column-list) · [Star clause](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-star) · [JOIN](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-join)

| Other malformed owner input | Token types in both dialects | Static result before | Raw SQLGlot in both dialects |
| --- | --- | --- | --- |
| `SELEC * FROM orders` | VAR STAR FROM VAR | Unsupported, parse_error | ParseError |
| `SELECT * FROM` | SELECT STAR FROM | Unsupported, parse_error | ParseError |
| `SELECT * FROM orders WHERE` | SELECT STAR FROM VAR WHERE | Unsupported, parse_error | ParseError |
| `SELECT SUM(amount FROM orders` | SELECT VAR L_PAREN VAR FROM VAR | Unsupported, unmodeled_statement_boundary | ParseError |

These four produced zero static findings and zero relations. SQLGlot produced no tree to regenerate. The fourth was already excluded by the static script boundary check. All four valid controls completed. Explicit and implicit constant aliases and COUNT(*) had zero findings. Only the projection star returned a select_star finding.

## Cross-engine investigation

The baseline probe used two separately named synthetic CSVs with valid VARCHAR id and DECIMAL amount columns, an accepted typed snapshot, and id as the comparator business key. An early fixture attempt mapped one physical file to two relations and failed ingestion. It supplied no evidence about parsing. The corrected probe asserted snapshot availability first. A separate two-table in-memory DuckDB 2.0.1 connection ran each submitted original directly. Only the independent oracle executed those malformed inputs.

| Case | Static API / analyze CLI before → after | Typed native and CSV-native before → after | Generalized, CSV-generalized and diagnose CLI before → after | Original submitted to standalone DuckDB |
| --- | --- | --- | --- | --- |
| P-21A | Completed / 0 → unsupported / 3 | Missing left input → same unsupported query | Missing named input → same unsupported binding / 3 | BinderException, star had no input columns |
| P-21B | Completed / 0 → unsupported / 3 | Explicit outputs required → missing_projection during parse | Empty projection at binding → missing_projection during parse / 3 | ParserException |
| P-21C | Completed / 0 → unsupported / 3 | Ineligible join kind → missing_join_condition during parse | Ineligible join shape → missing_join_condition during parse / 3 | ParserException |
| SELEC typo and missing FROM relation | Unsupported / 3 → parser_failure / 3 | Unsupported parse → structured parser_failure | parse_failed → structured parser_failure / 3 | ParserException for both |
| Trailing WHERE | Unsupported / 3 → missing_where_condition / 3 | Unsupported parse → missing_where_condition | parse_failed → missing_where_condition / 3 | ParserException |
| Unclosed SUM | Unsupported / 3 → unmatched_delimiter / 3 | Unsupported parse → structured parser_failure | parse_failed → structured parser_failure / 3 | ParserException |

Both native adapters keep the top-level compatibility gap code unsupported_native_query for these inputs. The generalized parse gap code is parse_failed. The diagnose CLI returned exit 3 on all seven before and after. The loopback POST handler calls the same static API. Seven new HTTP cases verify the exact final JSON and no-store response. Public-demo routing remains covered by the existing frontend suite.

Before the change, traps on native duckdb.connect and generalized.execute stayed untouched across all four debugger APIs and all seven owner cases. Permanent tests apply these traps to every malformed static corpus row, including legal DuckDB lookalikes outside the debugger subset. No tested debugger path executed repaired SQL or produced a successful report for these cases. The two successful baselines in each admitted investigation still use the exact submitted SQL around generated diagnostic siblings.

A related defect did reach the debugger execution path. Using engine sources read from HEAD, the accepted sales manifest and `SELECT ,tx_id FROM transactions`, all four APIs opened one DuckDB connection. Both generalized invocations entered generalized.execute once. The native pair returned failed/native_engine_error (ParserException), and the generalized pair returned failed/engine_execution_failed. SQLGlot had discarded the empty projection item during planning. The original SQL still stopped the investigation. Repeating against the working sources returned unsupported/empty_projection_item in all four with zero connections and zero execution calls. The corpus exercises this shape using the registered orders relation.

DuckDB accepted `SELECT * AS label FROM orders` and returned both column values. The static star-alias restriction therefore applies only to Databricks mode. DuckDB-specific controls also execute FROM-first SELECT, prefix aliases, trailing projection commas, EXCLUDE and POSITIONAL JOIN directly. The two debugger engines independently enforce their existing admission rules. [DuckDB star expressions](https://duckdb.org/docs/2.0/sql/expressions/star) · [DuckDB FROM and JOIN](https://duckdb.org/docs/2.0/sql/query_syntax/from)

## Implementation and alternatives

The shared parser mixin uses the configured dialect's expression parser. It checks explicit SELECT projections, empty list slots, missing alias names, empty ON/WHERE/HAVING predicates, empty USING and GROUP BY, and demonstrably scalar CTE bodies. This runs while the relevant introducer or delimiter is still available. The Databricks subclass checks source-backed projection stars under aliases. COUNT(*) and ordinary aliased expressions keep their normal paths. The static adapter also stops before scope discovery when SQLGlot cannot establish a CTE body as a query. Such an unmodeled body can produce an ordinary unsupported_scope gap.

The existing static template preparer, script splitter, node/depth checks and output encoder retain their roles. A static unmatched delimiter can identify the actual unmatched token while the suffix remains unassessed. A lexical failure can leave the entire script unattributable. For reliably separated statements, all scope analysis stops on the affected statement, including its CTE dependents. Mutating a required CTE in the parcel script retained the other statement's four findings. Mutating the second statement retained the first statement's three findings.

An AST-only check would miss the decisive P-21C distinction. Text searches would confuse quoted names, comments and literals with clauses. Comparing regenerated strings would also flag benign formatting and implicit aliases. A separate grammar or an execution-based static check would add dependencies and change the parser-only boundary. The narrow hooks depend on SQLGlot internals at the pinned version. The corpus and the existing execution oracles are required checks when upgrading that pin.

## Report and source-location evidence

The [editor contract](../docs/guides/static-xray.md#syntax-diagnostic-contract) specifies field names, diagnostic codes, normalization, precision and navigation. [Debugger integration](../docs/guides/generalized-diagnostics.md) covers raw-input coordinates. Static v1.0, native v1.1, CSV-native v1.2 and generalized v1.3 retain their status and serialization conventions. Only syntax gap objects gain fields. Consumers can still read the existing gap code. Static mixed scripts retain their aggregate incomplete status. Binding limitations and runtime engine errors keep separate meanings.

| After-fix static diagnostic | Category | Statement | Source, half-open code-point offsets | One-based start → exclusive end |
| --- | --- | --- | --- | --- |
| wildcard_alias | malformed_sql | s1 | exact_token `orders` [9, 15) | (1, 10) → (1, 16) |
| missing_projection | malformed_sql | s1 | insertion_boundary [6, 6), empty excerpt | (1, 7) → (1, 7) |
| missing_join_condition | malformed_sql | s1 | exact_token `ON` [36, 38) | (1, 37) → (1, 39) |

All three now have zero ordinary findings, scopes and source candidates. Each carries human-readable detail and correction guidance. The source mapper inverts the preparer's ordered edits, checks token type and offsets against original tokens, and compares the sanitized and original slices. It makes no first-occurrence text search. The long-script tests place the failing statement first, middle and last, with repeated ON text, a non-BMP character, BOM, CRLF and two template replacements. Separate cases check repeated missing projections, EOF, native raw coordinates, statement-only navigation, unknown ranges and uncertain boundaries. Only one structural issue per malformed statement is reported. Large excerpts and tokenizer failures can yield a null location.

## Local verification

The [production syntax suite](../tests/production/test_sql_syntax.py) includes 38 malformed Databricks cases, 30 valid static controls and seven DuckDB execution controls, plus mixed-script, navigation, CLI and admission tests. Some spellings have different validity in the two dialects. Assertions cover expected absences, the exact original DuckDB result or failure class, pre-execution instrumentation and eligible baseline rows. The new [HTTP contract checks](../tests/frontend/test_syntax_contract.py) cover all seven malformed owner cases. Applied the [SQL golden verification skill](../.agents/skills/sql-golden-verification/SKILL.md) manually using labeled controls, direct parser inspection, independent DuckDB execution and fixture comparisons.

| Command or check in the project environment | Observed outcome |
| --- | --- |
| Existing production tests before adding new test files | 265 passed in 14.42 s |
| First focused syntax run | 83 passed, 1 failed. The proposed label expected complete coverage for a VALUES CTE. Its generated relation already has an unsupported_relation gap. Corrected the new label and asserted that gap as well as the outer star. |
| `python -m pytest -q tests/production/test_sql_syntax.py --tb=short` | 90 passed in 23.09 s, exit 0 |
| `python -m pytest -q tests/production --tb=short` | 355 passed in 72.64 s, exit 0, including all 90 focused tests |
| `python -m pytest -q tests/feasibility --tb=short` | 166 passed in 28.07 s, exit 0 |
| `TRACESQL_TEST_BROWSER=msedge`, `python -m pytest -q -s tests/frontend --tb=short` | First run had 13 passes and 19 browser setup errors. The sandbox closed Edge at startup. Authorized rerun with headless Edge 159.0.4402.55 passed all 32 in 81.32 s, exit 0. |
| Actual analyze and diagnose CLI subprocesses | All 14 owner-case invocations returned 3, empty stderr and the corresponding API's exact JSON. Existing successful diagnostic CLI and static exit-policy checks passed in production. |
| Existing CI adapter step with the new HTTP suite, run locally | `python -m pytest -q tests/frontend/test_reports.py tests/frontend/test_syntax_contract.py` passed 12 tests in 0.83 s. |
| `python -m pip check` | No broken requirements, exit 0 |
| Offline wheel build, install and subprocess smoke | The first build encountered existing wheel staging metadata (WinError 183). A fresh source copy reached wheel creation but pip could not create the file under the sandbox temporary path. An authorized offline build from a clean copy succeeded. Installed with --no-index --no-deps into a new temporary target. Verified imports came from that target, static analysis loaded no DuckDB engine, the parcel digest matched, and the installed diagnose CLI returned missing_projection and exit 3. |

Final suites had 553 passes and zero skips. Earlier and focused runs overlap this total. No canonical fixture or pre-existing test expectation changed.

### Canonical and execution controls

The generated parcel report was 92,734 bytes with SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`, matching the prior acceptance record. Observed 21 scopes, 15 CTEs, 9 catalog source candidates, 1 unresolved-input edge, 32 dependency edges and 7 findings. The three stored static exports also passed the existing serializer comparisons.

Separately loaded the engine sources from a temporary git archive of HEAD and the working sources in distinct Python processes. The same accepted sales inputs, supplied comparator where applicable, and generalized example manifest produced matching pre/post report lengths and SHA-256 digests.

| Successful sales report | Bytes | SHA-256 |
| --- | ---: | --- |
| Native comparator | 10,456 | `f455e5e2664ab060c7fa1d96d61d21d7d35e90aa6ea1fb0eb64885d8a123dd0d` |
| CSV-native comparator | 12,604 | `5a67a8cf3cfb435ceeae941947a2670fe0013d6c88bbc76f3bc56a0c1afda430` |
| Generalized typed | 17,147 | `1a60e6ec49472476417a01c63043873d37393f055713ec3f92b960034950cc7c` |
| Generalized CSV | 18,540 | `f7d35a63c5d0a299c388502c3081e8e53c01b39d0695a5cb33acf61259de5e90` |

Existing production and feasibility oracles exercise simultaneous loss/duplication, partner multiplicity, TRUE/FALSE/UNKNOWN, exact decimal contributions, CTE checkpoints, key occurrence counts, composite grain and typed reference schemas. Prior review evidence informed the controls. [Generalized independent-review remediation](t010-e-f-remediation.md) · [Static remediation and retest](t011-static-xray.md) · [Static feasibility](t009-a-static.md) · [Native feasibility](t009-b-native.md)

### Limits, changed files and review handoff

Static analysis uses the installed SQLGlot dialect parser without executing SQL. Its input, statement, token, nesting, AST, scope, graph, finding, excerpt and serialized report limits still apply. Generalized parsing reuses the token list after its existing budgets, and diagnostic gaps go through the existing report fitter. Native execution continues to validate the snapshot, restrict eligible statements, disable external access and verify the original baseline within the read-only transaction. Feasibility and production limit tests ran as part of the complete suites. The changes add no runtime network service, dependency, public execution route or analytical rule.

| Area | Paths changed for T012-B-S |
| --- | --- |
| Shared checks and adapters | `src/tracesql/syntax.py`, `static.py`, `static_sql.py`, `static_templates.py`, `native_sql.py`, `native.py`, `planner_sql.py`, `generalized.py` (all under src/tracesql) |
| Tests | `tests/production/test_sql_syntax.py`, `tests/frontend/test_syntax_contract.py`, `.github/workflows/ci.yml` (include the HTTP cases in the existing adapter test step) |
| Contracts and tracking | `docs/guides/static-xray.md`, `docs/guides/generalized-diagnostics.md`, `TASKS.md`, `PROJECT_STATE.md`, `HANDOFF.md`, `EVIDENCE_PACK.md`, `evidence/capability-log.md`, this record |

Independent reviewer: rerun the three owner inputs and both dialect lookalikes with and without ON. Inspect the alias and normalized token spans, including the zero-width projection marker. Re-run the commands above, check unsupported template and CTE cases, and compare the canonical fingerprints. Inspect the execution traps and both original-baseline call sites. An additional useful control is a valid dialect-specific expression beside an error in another statement. This is bounded recognition of proven shapes. SQLGlot can still accept or fail on syntax beyond this corpus, and semantic validity depends on the actual dialect and catalog.

Owner-reported frontend follow-up for T012-B-S-UI includes P-25 asset cache invalidation, P-26 button dimensions, P-27 Find over expanded Dependency Explorer, P-28 duplicate Expand controls, P-29 selectable Load Example placeholder, and verified syntax highlighting. The owner generally accepted the earlier frontend fixes after bypassing the browser cache. P-23 and P-24 were mitigated by refreshing with cache disabled. Their cause remains unconfirmed. Independent review and owner authorization are pending.

Final local Git check showed main at the original checkpoint with 26 modified tracked files, 55 untracked files and an empty index. This inventory includes the incoming workbench changes. The example exports and historical feasibility files had no diff against HEAD. `git diff --check` exited 0.
