# T012-B-S-R3 · Independent F2 review

16 December 2026 · Level 2 · **CHANGES REQUIRED**

F2 corrects the six exact R2 inputs. A reserved word after explicit DuckDB table AS still reaches connection setup in all four debugger paths. The same alias hook can also label a valid quoted DuckDB alias malformed. Missing items in adjacent grouping forms still disappear during normalization. Backend closure and T012-B-S-UI remain on hold.

## Verification of the three corrections

Applied the SQL golden verification skill. Used the prior review ledger and documented Databricks grammar to set expectations before comparing reports. Ran original SQL on local DuckDB 2.0.1 with SQLGlot 30.40.0 in the project environment. The synthetic orders and customers relations each contained one row with `id = 'A'` and `amount = 2.00`. Databricks expectations are documentation-backed. No warehouse execution was performed. [F2 implementation record](t012-b-s-f2-final-remediation.m) · [Prior independent review](t012-b-s-r2-remediation-review.md)

| Finding | Exact repro result in Databricks static analysis | DuckDB control |
| --- | --- | --- |
| R2-01 | `SELECT * FROM orders AS (id, amount)` → `missing_table_alias` at AS [21,23). | Original rejected by DuckDB. `AS o(id, amount)` returned the expected row. |
| R2-02 | `USING (1)` → `invalid_using_item` on the literal [47,48). `USING (o.id)` → the same code on the dot [48,49). | Both originals rejected. An unqualified shared identifier, quoted names and a trailing comma succeeded in their applicable controls. |
| R2-03 | Final comma in GROUP BY → `empty_group_item` [40,41). ORDER BY → `empty_order_item` [32,33). GROUPING SETS → `empty_group_item` [56,57). | Each exact original was legal and returned the same rows as its no-comma control. The shared parser accepted them in DuckDB mode. |

All six exact static inputs returned `unsupported`, category `malformed_sql`, statement `s1`, and empty findings, scopes, dependencies and source candidates. Independently checked half-open source ranges, one-based coordinates, excerpts and guidance. With traps on the connector and generalized executor, 14 malformed shared inputs produced 56 structured rejections across typed native, CSV native, typed generalized and CSV generalized. The traps registered zero calls. Replayed the 60-case corpus with the original SQL and independent DuckDB oracle. All DuckDB outcomes matched, and all static outcomes matched R2, including P-21A/B/C, the nine earlier corrections and the DuckDB-only V15 control. The same five Databricks interpretations remain inconclusive. [Original corpus](t012-b-s-r-independent-review.md#independent-adversarial-corpus)

The source-mapping probe put a repeated dot, BOM, CRLF, an emoji and two substitutions before a malformed USING item in s2. The final dot mapped to normalized [103,104), line 2 columns 82–83, and UTF-16 [104,105). The s1 star finding remained. The separate contract probe verified exact, insertion, statement-level and unavailable locations. The HTTP suite exercised canonical serialization and local/public routing. Zero-width diagnostics still need a caret, point widget or gutter marker after document verification and UTF-16 conversion. [Diagnostic contract](../docs/guides/static-xray.md#syntax-diagnostic-contract)

## Confirmed findings

**R3-01 · High · A DuckDB reserved word can pass the explicit alias guard and reach the engine.** Local DuckDB rejected `SELECT id FROM orders AS WHERE` with ParserException. SQLGlot supplies an unquoted Identifier, and the F2 guard treats the word as valid because its text passes Python's `isidentifier()`. All four debugger adapters reported parse Complete and opened one connection each. Each submitted the original SQL to statement extraction once. Extraction failed before any baseline or diagnostic sibling ran. All returned Failed, with `native_engine_error` or `engine_execution_failed`. Quoting the same name as `"WHERE"` returned `('A',)` in all four modes with two executions of the exact original. Validate unquoted alias names with the applicable dialect's identifier rules and verify pre-connection rejection against the quoted control. This finding relies on direct DuckDB behavior. [Alias guard](../src/tracesql/syntax.py#L141-L153) · [Native extraction](../src/tracesql/native.py#L74-L88) · [Generalized extraction](../src/tracesql/planner_execute.py#L49-L68)

**R3-02 · Medium · The alias guard can assert a syntax error on a valid DuckDB alias.** On the installed DuckDB, `` SELECT "where".id FROM orders AS `where` `` resolved the quoted qualifier and returned `('A',)`. The shared parser instead raised `missing_table_alias` at the opening backtick. Its tokenizer does not represent that syntax as a single alias identifier, but the F2 guard turns that mismatch into a definitive error. DuckDB's own extraction preserved the original spelling. Treat this case as unsupported parser coverage if the parser cannot model it, or preserve the engine-accepted quote form, and pair it with the double-quoted control. [Alias guard](../src/tracesql/syntax.py#L141-L153)

**R3-03 · Medium · Adjacent grouping forms still drop missing items.** `SELECT count(*) FROM orders GROUP BY id, WITH ROLLUP` and the WITH CUBE equivalent received Incomplete with ordinary scope analysis and no syntax diagnostic. Databricks documents the suffix after a complete grouping list, and removing the comma yields the documented form. The suffix parser consumes tokens after the discarded separator, so the final-token check no longer sees it. The same loss occurs inside `ROLLUP(id,,amount)` and `GROUPING SETS ((id,,amount))`, where the nested expression lists bypass the item callback and the closer check sees no final comma. Local DuckDB rejected both nested malformed forms and accepted the nested grouping control with a populated list. Recover the missing item at the relevant list boundary and pair with the legal suffix and nested controls. [Grouping hooks](../src/tracesql/syntax.py#L106-L132) · [Group final-token check](../src/tracesql/syntax.py#L238-L246) · [Databricks GROUP BY grammar](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-groupby)

## Fresh suite results and compatibility

| Command in the project virtual environment | Result |
| --- | --- |
| `python -m pytest -q tests/production/test_sql_syntax.py -k f2 --tb=short` | Exit 0, 28 passed and 123 deselected in 1.29 s. |
| `python -m pytest -q tests/production --tb=short` | Exit 0, 416 passed in 25.84 s. |
| `python -m pytest -q tests/feasibility --tb=short` | Exit 0, 166 passed in 13.61 s. |
| `TRACESQL_TEST_BROWSER=msedge` and `python -m pytest -q -s tests/frontend --tb=short` | Exit 0, 40 passed in 28.00 s on headless Edge 159.0.4402.55 with authorized launch outside the sandbox. |
| Independent corpus, extraction, source-location and parity probes | Exit 0. Observations and residual defects above. |
| `git diff --check` | Exit 0. |

The full suites total **622 passed, zero failures or skips**. The focused run overlaps that total. Fresh working and isolated HEAD source runs produced identical report lengths and SHA-256 digests and matched all five historical checkpoints. Parcel stayed at 92,734 bytes with SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`. Its 21 scopes, 15 CTEs, nine source candidates, one unresolved input, 32 edges and seven findings were preserved. The typed native, CSV native, typed generalized and CSV generalized exports matched the recorded 10,456-, 12,604-, 17,147- and 18,540-byte fingerprints respectively. [Checkpoint fingerprints](t012-b-s-r2-remediation-review.md#fresh-verification)

HEAD is `84cfb5aa285296943f21f15eeea5a04a9ea29a97`. Entry contained 26 modified tracked files, 59 untracked files and zero staged files. Final status contains 26 modified tracked files, 60 untracked files and zero staged files. Review changes comprise this evidence and the task register. No production code, test or canonical fixture was edited.
