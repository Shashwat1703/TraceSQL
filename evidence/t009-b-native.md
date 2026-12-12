# T009-B · Generic native DuckDB feasibility

13 December 2026 · **Pass for the bounded experiment 2 profile.** One generator reconciled two distinct shapes, a renamed schema and input changes. The final native run passed 33 tests. The combined run passed 57. The owner approved this bounded result, retained SQLGlot, DuckDB and independent sibling diagnostics, and deferred improvement candidates to Build. Plan remains open. This evidence applies to A01–A03, A07, B04, B06–B08, C02–C03 and D01. [Protocol](../docs/planning/feasibility-experiments.md#2-generic-baseline-and-contribution-reconciliation) · [Independent tests](../tests/feasibility/test_native_diagnostics.py)

## What ran

The synthetic [case definitions](../tests/feasibility/native_cases.py) create fresh in-memory tables and start a read-only transaction. A write attempt in a separate control raised a transaction error as expected. The [probe](../tests/feasibility/native_probe.py) uses SQLGlot to bind aliases, check column references and select the source, join, predicate, grouping expressions and decimal measure. The manifest supplies the business key and comparator. For the sales case the manifest supplies per-key policy amounts and group assignments from §11. All other exported cases use the population immediately before WHERE. These comparators carry their own labels. A separate test changes the warehouse comparator to 11 and observes the same baseline of 10 with a delta of −1.

Each supported run executes the original query verbatim before and after its sibling SELECTs. Both results must agree on names, positions, types, typed row frequencies including NULLs, and row sequence for the ordered cases. The test suite also checks the expected populations and arithmetic independently. The probe compares retained rows to the TRUE subset of the earlier checkpoint and rolls up the contributions in Python using Decimal arithmetic. These grouped rows must equal the original result with the same multiplicities.

### Expected and observed

All rows below matched the labelled expectations. Counts describe the input and pre-aggregation output. Per-case times cover snapshot setup and diagnosis in the final export run, excluding replay. They are single observations on tiny synthetic data.

| Replayable SQL | Rows | Distinct non-NULL keys | Comparator → observed | Signed change | Time |
| --- | --- | --- | --- | ---: | ---: |
| [Sales](t009-b/sales.sql) | 3 → 3 | 3 → 2 | 35,000 → 25,000 | −10,000 | 72.17 ms |
| [Extra mapping](t009-b/extra_mapping.sql) | 3 → 4 | 3 → 2 | 35,000 → 30,000 | −5,000 | 35.84 ms |
| [Warehouse](t009-b/warehouse.sql) | 4 → 2 | 4 → 2 | 26 → 10 | −16 | 27.14 ms |
| [Renamed](t009-b/renamed.sql) | 4 → 2 | 4 → 2 | 26 → 10 | −16 | 27.00 ms |
| [Changed](t009-b/changed.sql) | 4 → 3 | 4 → 3 | 26.25 → 21.25 | −5 | 30.03 ms |
| [Duplicate key](t009-b/duplicate.sql) | 5 → 3 | 4 → 2 | 33 → 17 | −16 | 33.06 ms |
| [NULL key](t009-b/null_key.sql) | 5 → 3 | 4 → 2 | 27.25 → 11.25 | −16 | 28.22 ms |
| [LEFT JOIN](t009-b/left.sql) | 4 → 4 | 4 → 4 | 0 → 0 | 0 | 30.62 ms |
| [LEFT JOIN then WHERE](t009-b/left_filter.sql) | 4 → 1 | 4 → 1 | 0 → 0 | 0 | 32.48 ms |

- **Sales.** T001, T002 and T003 had 2, 0 and 1 partners. Changes were +10,000, −20,000 and 0. The November 2026 P001 North group produced 25,000 against 15,000. UNMAPPED was absent against 20,000. A second C003 mapping produced two T003 matches and a +5,000 contribution change for that key. The original group total column was DECIMAL(38,2).
- **Warehouse.** The no-join query and its renamed counterpart produced TRUE/FALSE/UNKNOWN counts 2/1/1. S1 and S4 contributed 7 and 3. S2 was FALSE (−5) and S3 UNKNOWN (−11). A fell from 15 to 10 and B was absent against 11. After changing S3 to OK with 11.25 units, B appeared with 11.25, and only S2 was missing. A duplicated S1 raised the TRUE count to 3 and its bucket to 14. The NULL-key variant retained 1.25 separately. Both identity controls limited claims to key buckets.
- **LEFT JOIN.** A non-NULL right equality key identified a successful match independently of the measure. K1 matched a NULL cost. K2 and K4 were unmatched, including the NULL-key case. K3 matched zero. The ordered result was A NULL, B NULL, C 0, D NULL. With the additional filter, counts were 1/1/2 and only C remained. Missing groups, present NULL groups and zero proved distinguishable even when the overall total stayed zero.

### Replay and interpretation

Run each linked SQL script in a fresh DuckDB session. Each contains typed data setup, the read-only transaction, both baselines and all siblings. No SQL parameters are required. The generated input query lists business keys, the optional right-input query lists join keys and the partner query gives a match flag per occurrence. The before-filter query returns business key, group columns, measure and three-valued predicate. The contribution query returns the surviving key, groups and measure. Python computes the summary and applies the comparator. The [exporter](../tests/feasibility/export_native.py) replayed nine scripts on new snapshots, checking the 35 sibling result sets and 18 baselines against the recorded typed results, including ordered baseline sequences.

The [observed JSON](t009-b/observed.json) records baseline columns and rows, checkpoint summaries, comparator, signed breakdowns and raw query and UTF-8 setup SHA-256 hashes. The exporter excludes raw checkpoint result sets from the JSON. The sibling SELECTs in the replay scripts reproduce those result sets on the supplied synthetic inputs. Each key/group entry is [bucket, comparator, observed, delta]. Check the absence lists alongside null values. For arithmetic an absent contribution has weight zero. A present all-NULL group retains NULL and an unknown delta. The net compares population sums, ignoring NULL measures as SUM does. An empty population contributes zero to this comparison. Each setup hash identifies the exact synthetic setup including modifications. SHA-256 was `663ffb904e99840882d8a4851459bb7da5030e6f1fc3529f8b221d0e89a7d405` for the case file and `962203e9a4043e3cb4cfbafcbcba0f3b3b7bf7408086559fc159fadf31626ac1` for the tests with inline controls.

## Bounds of the pass

One local SELECT, a text business key on the first table, zero or one same-type ordinary equality INNER or LEFT JOIN, optional text-column equality to a string literal, explicit DATE or VARCHAR groups in projection order, and one final SUM of a decimal column. Joined columns require qualification. The tested date expression truncates a DATE to month and casts back to DATE. Ordering by the full group list is supported. A match count aggregates occurrences in the same business-key bucket, so repeated or NULL identifiers cannot support record attribution.

Eight baseline-only controls checked independently expected row bags on DISTINCT, star, duplicate projection, COUNT grouping, HAVING, ranking over all peers, UNION ALL and correlated EXISTS. All rejected instrumentation and retained their original outputs. Additional negative controls rejected LIMIT, multiple statements, random ordering and rollup. The probe materializes small, trusted synthetic inputs and checkpoints locally. Wider SQL binding, complex expressions, file ingestion, isolation, production-scale performance and cross-engine equivalence require separate evidence.

## Command record

From the repository root in PowerShell, each row with Python arguments uses the exact prefix `& .\.venv\Scripts\python.exe`. The owner-authorized installation added DuckDB to the existing venv. [Native pins](../tests/feasibility/requirements-native.txt) include the original [static pins](../tests/feasibility/requirements-static.txt).

| Arguments or command | Exit | Observation |
| --- | ---: | --- |
| `git status --short --branch --untracked-files=all` | 0 | Existing planning and static experiment changes on main. |
| `-m pip freeze` | 0 | Seven existing packages, including SQLGlot 30.40.0 and pytest 9.2.0. |
| `-m pip --isolated --disable-pip-version-check install --only-binary=:all: --no-cache-dir --index-url https://pypi.org/simple --retries 0 --timeout 15 duckdb==2.0.1` | 1 | Default sandbox reported no matching distribution. |
| Same command with scoped network approval | 0 | Installed DuckDB 2.0.1 from the Windows ABI3 wheel. |
| `-c "import sys, duckdb, sqlglot, pytest; print(sys.version.split()[0], sys.prefix != sys.base_prefix, duckdb.__version__, sqlglot.__version__, pytest.__version__)"` | 0 | `3.13.17 True 2.0.1 30.40.0 9.2.0` |
| `-m pip check` | 0 | No broken requirements on either check. |
| `-m pip --isolated --disable-pip-version-check install --no-index -r tests/feasibility/requirements-native.txt` | 0 | All eight pins already satisfied. |
| `-m pytest -q tests/feasibility/test_native_diagnostics.py --tb=short --durations=5` | 1 | First run, 6 failed and 23 passed in 1.36 s. |
| Same native command after correction | 0 | 29 passed in 1.21 s. |
| Same native command with JOIN/WHERE and comparator controls | 0 | 32 passed in 1.46 s. |
| Same native command with empty-output and stronger row checks | 0 | Final run, 33 passed, 0 failed, 0 skipped in 1.43 s. |
| `-m pytest -q tests/feasibility --tb=short --durations=5` | 0 | 56 passed in 1.69 s, then 57 passed in 1.59 s. No failures or skips. |
| `tests/feasibility/export_native.py` | 0 | Both exports replayed nine cases. Final process wall time 1.71 s. |

The first join and replay tests failed at construction of the partner query. SQLGlot's `set()` mutates its receiver and returned `None`. Separating the copy and mutation fixed the failure. No test expectation was relaxed. The implementation also takes filter presence from the AST and checks ordered baseline sequences during export replay.

**Decision.** Retain the native, sibling-query approach provisionally. The next local uncertainty is whether typed file ingestion preserves these populations. Run the [experiment 4 file gate](../docs/planning/feasibility-experiments.md#4-typed-file-and-population-validation) when authorized. Experiment 3 depends on independent, permitted Databricks reference access.
