# T012-B-S-F · Independent review remediation

Level 2 · R-01 through R-05 corrected locally, pending independent verification. The [independent review](t012-b-s-r-independent-review.md) records the original CHANGES REQUIRED verdict and independently verified P-21A/B/C fixes. Entry HEAD was 84cfb5aa285296943f21f15eeea5a04a9ea29a97 with 26 modified tracked files, 56 untracked files and an empty index.

## Reproduction and correction

Applied the SQL golden verification skill using the reviewer's labels, synthetic typed and CSV inputs and original-SQL DuckDB 2.0.1 controls. Replayed the 60-case corpus and separate instrumented execution probe before editing the parser. The nine failure rows had no syntax diagnostic. SQLGlot 30.40.0 consumed the separators or AS while building a tree that still had enough structure for analysis.

| Finding and corpus IDs | Before | Local correction and controls |
| --- | --- | --- |
| R-01 · M01, M04 | Static admitted both lists, including the nested SELECT. The wildcard variant completed with a star finding. Regeneration omitted the comma. | Databricks checks the consumed projection separator immediately before FROM. Reports trailing_projection_comma. DuckDB still executes a supported trailing-comma projection. |
| R-02 · M21 | Static admitted the relation without its AS. All four debugger paths opened a connection on the explicit-column input before the original failed extraction. | The table-alias parser checks whether it consumed explicit AS without producing an alias. Reports missing_table_alias. Derived and joined inputs, quoted names, implicit aliases and CAST have separate controls. |
| R-03 · M08, M09, M24 | Missing list items disappeared. The grouped SUM with a leading grouping comma reached extraction on all four paths. Its leading ORDER BY comma variant reached extraction on the comparator paths. | Check the actual item parser for grouping, grouping sets and ordering. Reports empty_group_item or empty_order_item. Empty grouping sets, positional keys, ordering modifiers and window ordering have valid controls. |
| R-04 · M06, M07 | Partial lists regenerated with their holes removed. The optional-wrapper parser also accepted unparenthesized USING id. | Inside JOIN criteria, require the parenthesized list and inspect its individual slots. Reports using_parentheses or empty_using_item. The DuckDB trailing USING comma still parses and remains outside debugger admission. |
| R-05 · M05 | Databricks-mode analysis admitted COALESCE(id,) after the argument parser dropped the separator. DuckDB executed the submitted form. | Check the final consumed token of the ordinary function argument list before its closing parenthesis in Databricks mode. Reports trailing_function_comma. Nested calls, named arguments and string literals have controls. |

All nine now report unsupported/malformed_sql with no ordinary findings, scopes or source candidates. The shared checks inspect the dialect parser's current and previous tokens at list-item or alias boundaries. This preserves source evidence without reparsing generated SQL. Only the Databricks subclass enables the trailing separator checks. The report fields and versions remain compatible. All new codes use the existing exact-token fragment. A mixed-script test verifies the second statement's AS in normalized code-point offsets and one-based coordinates after BOM, CRLF, supplementary Unicode and template substitution, while preserving the first statement's finding.

The 60-case replay changed the nine failure rows as expected. V15 also gained the Databricks comma diagnostic when submitted in Databricks mode. Its independent expectation is DuckDB-specific and the original still executed successfully there. The other 50 static outcomes held. M02 (projection comma at EOF), M03 (comma before UNION), L03 (standalone ALL), U01 (FROM-first) and U04 (UNION BY NAME) remain inconclusive for Databricks. No warehouse execution was performed. These checks cover the reviewed parser contexts, rather than a complete dialect grammar.

## Verification

| Local check | Result |
| --- | --- |
| New targeted review tests | 33 passed, including 18 malformed inputs and 15 location or legal controls |
| Existing syntax regressions | All 90 passed alongside the additions in the production suite |
| Complete production and feasibility suites | 388 passed in 22.67 s and 166 passed in 13.20 s |
| Frontend report and syntax HTTP tests | 17 passed in 0.93 s, including five new HTTP cases |
| Independent debugger and CLI probes | Four API paths trapped at connect/execute in the regression suite. The independent wrapper also counted extraction and original execution. Corrected shared malformed forms had zero calls at each boundary. Both CLI commands returned 3 with empty stderr on the six tested inputs. |
| Successful exports | Parcel 92,734 bytes, SHA-256 ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2. Typed native 10,456 bytes, CSV-native 12,604, generalized typed 17,147 and generalized CSV 18,540. Each SHA-256 matched the [recorded checkpoint](t012-b-s-cross-engine-correctness.md#canonical-and-execution-controls). |
| Packaging and patch checks | pip check passed. A clean offline wheel built, installed into a temporary target and produced the R-01 diagnostic without importing DuckDB. git diff --check passed. |

An intermediate corpus replay exposed an incorrectly placed block of parser methods and a missing attribute on the DuckDB parser. Correcting the method placement restored both parser paths. The final suites above had zero failures or skips. Browser layout tests were outside this backend remediation run.

Changed paths are src/tracesql/syntax.py, src/tracesql/static.py, tests/production/test_sql_syntax.py, tests/frontend/test_syntax_contract.py, docs/guides/static-xray.md, TASKS.md, PROJECT_STATE.md and this evidence file. Final Git inventory includes incoming work and totals 26 modified tracked files and 57 untracked files with an empty index. HEAD remains at the entry checkpoint. The next gate is independent re-review.
