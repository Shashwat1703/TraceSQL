# T012-B-S-R2 · Focused independent remediation review

15 December 2026 · Level 2 · **CHANGES REQUIRED. T012-B-S-UI should not proceed yet.**

All nine original adversarial failures now produce the expected structured rejection, and all three P-21 inputs remain corrected. The changed hooks still allow a missing explicit table alias name and invalid JOIN USING items to reach ordinary static analysis. The table-alias case reproduces a High correctness defect. Debugger admission stopped the residual alias and USING inputs before connection.

## Scope and independent method

Read the applicable repository, production package and test instructions, project state, release matrix, [original independent review](t012-b-s-r-independent-review.md), [remediation evidence](t012-b-s-f-review-remediation.md), parser hooks, report propagation and regression additions. Applied the SQL golden verification skill manually. Reused the original 60 independent labels, paired focused negatives with valid controls, verified offsets from original source, and queried unmodified SQL in local DuckDB 2.0.1 on one synthetic row per table (`id = 'A'`, `amount = 2.00`). Runtime was Python 3.13.17 and SQLGlot 30.40.0. Databricks judgments use published syntax and the already-reviewed cases.

Entry HEAD matched `84cfb5aa285296943f21f15eeea5a04a9ea29a97`, with 26 modified tracked paths, 57 individual untracked files and an empty index. Reviewed the prior frontend integration only through tests and the SQL diagnostic consumer contract.

## Eight known defects and corpus replay

| ID | Independent result |
| --- | --- |
| P-21A | Verified. `SELECT * orders` reports `wildcard_alias` at `orders` [9,15). |
| P-21B | Verified. `SELECT FROM orders` reports `missing_projection` at the insertion point [6,6). |
| P-21C | Verified. Explicit empty ON reports `missing_join_condition` at `ON` [36,38). |
| R-01 | Verified for reviewed forms. M01/M04 report `trailing_projection_comma` at [9,10) and [27,28). A wildcard projection also rejects without its ordinary star finding. DuckDB still accepts the legal trailing comma. |
| R-02 | M21 is corrected. The naked table AS reports `missing_table_alias` at [22,24), and stops before connection. A column list after an unnamed AS still bypasses the hook. See R2-01. |
| R-03 | M08/M09/M24 are corrected. The reports locate the empty grouping, ordering and grouping-set slots at [31,32), [34,35) and [46,47). An empty window ORDER BY item is also caught. Databricks final separators still bypass the hooks. See R2-03. |
| R-04 | M06/M07 and the unparenthesized variant are corrected. The first two report `empty_using_item` at [50,51) and [53,54). The unparenthesized variant reports `using_parentheses` at [36,41). Non-name items still bypass the check. See R2-02. |
| R-05 | Verified for the reviewed forms. M05 reports `trailing_function_comma` at [18,19). A nested COALESCE with the inner trailing comma also rejects in Databricks mode and runs in DuckDB. |

The three P-21 inputs and all nine original failing corpus rows independently returned `unsupported` with `malformed_sql`, statement `s1`, human-readable detail and guidance, the expected verified range, and zero findings, scopes, dependencies and source candidates. The original ledger recorded ordinary analysis instead for the nine rows. **60/60 replayed.** Fifty retained their prior static status, diagnostic and finding count. The nine corrected rows changed as above. The remaining change was V15, a DuckDB-only positive that still executed successfully in DuckDB. Databricks mode now rejects its trailing comma. DuckDB original outcomes matched the old ledger in all 60 cases, with unordered rows compared without regard to order. The same five Databricks interpretations remain inconclusive (M02, M03, L03, U01 and U04).

## Confirmed residual findings

**R2-01 · High · A column list masks a missing explicit table alias name.** `SELECT * FROM orders AS (id, amount)` returned Completed with `select_star`, one scope and one source, and the analyze CLI exited 0. Databricks requires a table alias name before its optional column list. Local DuckDB raised ParserException for the original, and `SELECT * FROM orders AS o(id, amount)` returned the expected row. The hook only rejects a None result. Here SQLGlot returns a TableAlias with `this=None` and a populated column list, and its DuckDB generator supplies `_t0`. This is the same missing-name condition as R-02. The explicit-column variant reached ordinary parse-Complete unsupported admission on all four debugger paths with zero connections. Validate the name itself for explicit relation AS in the applicable contexts, retain column aliases with a real relation name, and test that static results suppress the star finding and anchor the diagnosis to the original AS. [Table alias hook](../src/tracesql/syntax.py#L116-L121) · [Native table allowlist](../src/tracesql/native_sql.py#L35-L40) · [Databricks table alias grammar](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-names#table-alias)

**R2-02 · Medium · JOIN USING checks presence and wrapping while allowing invalid item shapes.** `SELECT * FROM orders o JOIN customers c USING (1)` and the corresponding `USING (o.id)` form each returned Completed with a star finding, one scope and two sources. Databricks defines a list of shared column names. Local DuckDB rejected both originals and accepted the single shared name `USING (id)`. The new item hook calls the general column parser and forwards a Literal or strips a qualifier from an exp.Column, respectively. All four debugger paths stopped on their existing USING admission rule with parse Complete and ordinary unsupported gaps, without connecting. Recognize a single delimited or plain column name in each slot before returning an identifier. Pair both negatives with a plain name, a quoted name, and DuckDB's valid trailing separator. [USING item parser](../src/tracesql/syntax.py#L170-L190) · [Databricks JOIN grammar](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-join)

**R2-03 · Medium · Databricks final grouping and ordering separators still lose the missing item.** `SELECT * FROM orders GROUP BY id, amount,` and `SELECT * FROM orders ORDER BY id,` each returned Incomplete with a star finding, one scope and one source. `SELECT COUNT(*) FROM orders GROUP BY GROUPING SETS ((id),)` received ordinary scope analysis as well. None had a syntax diagnostic. The documented Databricks productions require an item after each comma, and the new item hooks only reject when the next item starts on another comma. All three exact strings were valid on local DuckDB with the same rows as their no-trailing-comma controls. Cover the final separator in the affected Databricks list contexts, with a range on the comma and independent legal DuckDB controls including empty grouping sets. [Grouping and ordering hooks](../src/tracesql/syntax.py#L100-L114) · [Databricks GROUP BY grammar](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-groupby) · [Databricks ORDER BY grammar](https://docs.databricks.com/gcp/en/sql/language-manual/sql-ref-syntax-qry-select-orderby)

These probes exercise the changed hooks and their immediately adjacent cases. They establish no new debugger execution-boundary breach. The full set of tested valid controls also included nested CAST and function calls, explicit and implicit names, quoted keyword names, comments containing punctuation, ASOF USING, and positional grouping and ordering.

## Execution boundary and diagnostic contract

Independently set traps on the actual shared DuckDB connector and the generalized executor. Eleven malformed shared inputs, covering P-21B/C, the six shared corpus failures, unparenthesized USING and both grouped execution variants, produced 44 structured adapter rejections with zero connector or executor calls. Twelve additional adapter calls for the residual alias and two USING forms also made zero such calls and stopped at shape admission. In the separate connection-wrapper replay, the eligible DuckDB control `SELECT a: id, FROM orders` returned `('A',)` in all four modes. Each mode extracted the exact original once and executed it twice. CLI replay of the three P-21 cases and three corrected shared inputs gave exit 3 with empty stderr for both analyze and diagnose. The local HTTP replay returned canonical reports for malformed inputs with no-store. Public-demo returned 404 for the same POSTs.

Reran 13 diagnostic location/category assertions and independently checked the new missing-table-alias code with a BOM, CRLF, an emoji, an earlier AS inside a comment, and two template substitutions. The second statement's final AS mapped to normalized [68,70), one-based row 2 columns 47–49 and UTF-16 [69,71). The first statement retained its star finding. The source-normalized EOF projection still maps to [14,14), row 2 column 7, UTF-16 [15,15). A parser failure had a verified statement-level range at [8,40), a lexical failure had null location and statement attribution, and an unresolved template remained an ordinary unsupported gap. The frontend can distinguish `malformed_sql`, `parser_failure` and ordinary unsupported coverage using the published fields. The omissions above can still deprive it of a diagnostic entirely.

The existing editor helper rejects empty ranges. For insertion diagnostics, verify document identity through normalized provenance and bounds before converting the code-point offset to UTF-16. Render a position widget, caret or gutter marker, including at EOF. Use a tooltip or diagnostic row for the explanation. Use statement-level ranges for navigation and omit source navigation for null ranges. Static normalization and native raw-input conventions remain as documented in the previous review. [Static diagnostic contract](../docs/guides/static-xray.md#syntax-diagnostic-contract) · [Editor range helper](../src/tracesql/web/static/selection.js#L20-L29)

## Fresh verification

Inspected all 33 additions (18 malformed tests, nine static controls, five DuckDB controls and one mapping test) and the five HTTP additions. The tests exercise original SQL on DuckDB with connection and executor traps for shared negatives, and check exact reported spans for the selected anchors. The legal static tests primarily assert status. The HTTP tests establish canonical transport and cache behavior. Neither exercises the residual forms above. The retained corpus supplied independent exact checks on the nine original regressions. The temporary replay oracle initially counted the first grouping-sets comma at 45. Direct recount from the submitted string gave 46, and the independent probe passed on rerun.

| Command in the project virtual environment | Actual result |
| --- | --- |
| `python -m pytest -q tests/production/test_sql_syntax.py -k review --tb=short` | Exit 0. 33 passed, 90 deselected in 1.78 s. |
| `python -m pytest -q tests/production/test_sql_syntax.py -k 'not review' --tb=short` | Exit 0. 90 passed, 33 deselected in 10.75 s. |
| `python -m pytest -q tests/production --tb=short` | Exit 0. 388 passed in 30.39 s. |
| `python -m pytest -q tests/feasibility --tb=short` | Exit 0. 166 passed in 14.85 s. |
| `python -m pytest -q tests/frontend/test_reports.py tests/frontend/test_syntax_contract.py --tb=short` | Exit 0. 17 passed in 1.04 s. |
| `TRACESQL_TEST_BROWSER=msedge` with `python -m pytest -q -s tests/frontend --tb=short` | Exit 0. 37 passed in 33.14 s on headless Edge 159.0.4402.55 with authorized browser launch outside the sandbox. |
| Temporary Python replay, instrumented API/CLI and range/HTTP probes | All final probes exited 0, with observations above. The replay asserted against the preserved review ledger. |
| `git diff --check` | Exit 0. |

Full execution totaled **591 passes with zero failures or skips**. The 37 frontend tests include the prior inventory of 32 plus five HTTP additions. Focused invocations overlap that total.

Fresh working-tree and isolated-HEAD processes generated the following lengths and SHA-256 values, identical on both revisions and matching the recorded checkpoints. The comparator used the original typed sales fixture snapshot. The CSV and generalized runs used the accepted sales manifest and configured key/grain as appropriate.

| Export | Bytes | SHA-256 |
| --- | ---: | --- |
| Parcel | 92,734 | `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2` |
| Typed native | 10,456 | `f455e5e2664ab060c7fa1d96d61d21d7d35e90aa6ea1fb0eb64885d8a123dd0d` |
| CSV native | 12,604 | `5a67a8cf3cfb435ceeae941947a2670fe0013d6c88bbc76f3bc56a0c1afda430` |
| Typed generalized | 17,147 | `1a60e6ec49472476417a01c63043873d37393f055713ec3f92b960034950cc7c` |
| CSV generalized | 18,540 | `f7d35a63c5d0a299c388502c3081e8e53c01b39d0695a5cb33acf61259de5e90` |

Parcel retained 21 scopes, 15 CTEs, nine source candidates, one unresolved-input edge, 32 edges and seven findings. Both original parcel mutations retained the independent statement's four or three prior findings, respectively.

## Closure and Git

This was a focused review with local DuckDB and documentation-backed Databricks checks. The same five unverified interpretations are documented in the preserved corpus. The High residual table-alias finding and the two Medium omissions require backend remediation before approval. The diagnostic contract is usable once the syntax gate clears. T012-B-S-UI remains on hold.

Review changes comprise this evidence and the task register. The original review evidence and verdict were preserved. Final HEAD remained at the expected commit, with 26 modified tracked paths, 58 untracked files and zero staged paths. Production code, tests and canonical fixtures were left as received.
