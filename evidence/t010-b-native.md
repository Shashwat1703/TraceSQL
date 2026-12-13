# T010-B · Native baseline and checkpoint adapter

Official Build continued after the owner's review and approval of T010-A. The owner recommended GPT-6.2 Sol with Medium reasoning. Actual settings are unconfirmed.

## T010-A checkpoint

The starting diff covered 25 reviewed T010-A files. Targeted checks found no suspected credential markers or unexpected file types. The local checkpoint rerun passed 146 tests, and staged whitespace checks passed. The authorized initial commit was `63dd31eb14074b2df1b350a431cdbf62e52e13ea` and the push advanced remote `main` from `688c686`. [T010-A approval and review candidates](t010-a-build.md#owner-review-and-approval)

The initial GitHub workflow failed on `test_edge_csv` with 119 feasibility tests passed. Windows checkout replaced an embedded LF in a quoted field with CRLF. The assertion correctly distinguished the resulting string. `git -c core.autocrlf=true cat-file --filters` reproduced the transformation on the tracked blob, from 284 bytes to 292 with eight CRLFs. The new `.gitattributes` rule restores the original 284 bytes at checkout. The focused edge CSV regression passed locally without changing the fixture or its assertion. [Failed GitHub run](https://github.com/Shashwat1703/TraceSQL/actions/runs/49030584813)

The isolated T010-A CI correction `4307701ad049909ee8e18664cda5fb1d600cef32` was pushed and verified as the remote `main` ref. The new GitHub run passed installation, 120 feasibility tests in 10.42 s, 26 static production tests in 2.79 s, and the CLI smoke step. T010-B work is local. [Successful GitHub run](https://github.com/Shashwat1703/TraceSQL/actions/runs/49031216521)

## Native implementation and supported grammar

`run_native` accepts a local SQL string, named typed immutable input rows, a declared left-side text business key, an input population declaration and an optional contribution comparator. It creates its own in-memory DuckDB database, inserts validated values, opens a read-only transaction and checks materialized typed row multiplicities. It executes the original SQL verbatim before and after sibling diagnostics. The baseline comparison covers column names, column positions, logical types, exact values, NULLs, multiplicities and defined ordering. When SQL leaves ordering unspecified, the output uses canonical serialization order.

SQLGlot validates the supported flat DuckDB SELECT profile. The grouped profile has one or two registered tables, zero or one ordinary INNER or LEFT equality join on qualified columns with matching registered types, an optional text column compared with a string literal, DATE or VARCHAR grouping fields or the tested DATE month truncation, one exact decimal SUM, and optional ordering by all grouping expressions. Input types are VARCHAR, DATE and DECIMAL. The adapter rejects DISTINCT, windows, nested or set execution, stars, multiple statements, mixed-type join keys, and broader expressions or modifiers. DuckDB also checks that the original parses as exactly one SELECT. Rewrite eligibility and trusted-local execution are the scope of these checks. Production containment, CSV or Parquet ingestion, Databricks execution and web access have separate gates.

Sibling queries inspect the left input, optional right input and partners, pre-WHERE population, and surviving rows. The adapter verifies that predicate TRUE rows match the surviving row bag. Partner and join row frequencies reconcile against the typed key populations. The data-backed report has key flows, per-row match-count distributions, right-side NULL join keys, checkpoint counts, WHERE TRUE/FALSE/UNKNOWN, per-key and group contributions, and copyable sibling SQL. Nonunique or NULL business keys limit attribution to key buckets. Population completeness is caller-declared.

Native mode uses shared report fields and typed schema v1.1. Static output keeps v1.0. Native DECIMAL values serialize as exact strings, DATEs as ISO strings and SQL NULL as JSON null. Reconciliation marks absent, present NULL and present value separately, including zero. Signed changes compare either an explicitly supplied contribution reference or the immediate pre-WHERE population. An absent bucket has zero arithmetic weight. A present all-NULL bucket keeps an unknown delta. The report shows the net change, contribution from known group deltas, and how many group deltas are unknown. A difference establishes an observation for that snapshot and reference.

## Independent synthetic results

Tests used the T009-B fixtures as inputs. Expected typed row bags, match counts, key losses and sums were specified independently from the production adapter. Each measured baseline was also checked directly on a separately constructed DuckDB snapshot, with copied sibling SQL replayed on it.

| Case | Rows input → before WHERE → survivors | TRUE / FALSE / UNKNOWN | Independent result |
| --- | --- | --- | --- |
| Sales | 3 → 3 → 3 | n/a | T001 had 2 matches and +10,000, T002 had 0 matches and −20,000, and T003 had 1 match with zero change. North was 25,000 versus 15,000. UNMAPPED was absent versus 20,000. Net −10,000. |
| Warehouse and renamed input | 4 → 4 → 2 | 2 / 1 / 1 | A retained 10. S2 and S3 were filtered out. Net −16 from the pre-filter 26. |
| Modified input | 4 → 4 → 3 | 3 / 1 / 0 | B appeared with exact 11.25. Combined result 21.25 against 26.25, net −5. |
| Duplicate and NULL key | 5 → 5 → 3 each | 3 / 1 / 1 each | Repeated S1 remained a two-row bucket contributing 14. A separate NULL-key case retained 1.25 without assigning record identity. Both comparisons yielded −16. |
| LEFT JOIN | 4 → 4 → 4 | n/a | K1 matched a NULL measure. K2 and K4 had zero partners. K3 matched exact zero. Ordered groups were A NULL, B NULL, C zero and D NULL. |
| LEFT JOIN then filter | 4 → 4 → 1 | 1 / 1 / 2 | Only C zero remained. A, B and D became absent with unknown individual deltas. The population net was zero. |
| INNER JOIN then filter | 3 → 3 → 2 | 2 / 1 / 0 | T002 disappeared at the join and T003 at WHERE. T001 retained both matches. Baseline 20,000, net −5,000 against the pre-WHERE population. |

Additional controls checked DATE and DECIMAL join keys, including one repeated business key with different partner counts per occurrence, and exact DECIMAL(38,2) aggregation with a finite extreme DATE. The projection/filter candidate passed for a single typed input with explicit columns and optional supported WHERE. The duplicate-input control independently expected five inputs, three identical projected A rows, two distinct surviving keys, one repeated key and predicate causes 3/1/1. The profile has neither contribution amounts nor SQL features outside the tested subset.

## Verification record

- `python -m pytest -q tests/production/test_native_adapter.py` first passed 19 tests. An expanded run exposed a test injection that targeted a nonexistent table alias, so the intended faulty sibling never ran. The corrected test intercepts the exact generated output query and confirms that the adapter reports a reconciliation failure. The final focused run passed 27 tests in 1.83 s.
- Editable installation with `--no-build-isolation --no-index --no-deps`, `python -m pip check` and the standard wheel build passed in the existing Python 3.13.17 environment. Installed metadata reported SQLGlot 30.40.0 as the static dependency and DuckDB 2.0.1 in the native extra.
- `python -m pytest -q tests/feasibility tests/production` reported `173 passed in 19.43s` after adding the two-stage elimination control. The static import isolation check passed. Byte-for-byte CLI outputs and exit codes matched the pushed T010-A checkpoint for ordinary, incomplete and enterprise fixtures.
- The repository SQL golden-verification skill was manually read and applied before building the production expectations. Tests paired positive input with valid lookalikes, explicit rejection controls and an injected mismatch. The skill appeared in the host skill catalog. Automatic activation was not observed.

- Git whitespace checks passed for tracked and new files. The feasibility directory and approved specification match the Plan checkpoint.

## Next Build task

Recommend a typed CSV adapter into the validated native snapshot API. Preserve exact types, declared population and snapshot provenance, and rerun the reference cases through the ingestion path before connecting a thin local web interface.

The owner approved T010-B for the trusted-local profile. The authorized checkpoint was pushed as `1103aed0ecf2fc7e030ebcc85d05bb8f2b22b9e7` and passed remote CI. [Checkpoint record](t010-c-csv.md#t010-b-checkpoint)
