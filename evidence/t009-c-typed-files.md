# T009-C · Typed file and population validation

13 December 2026. **Pass for the tested explicit-schema CSV and same-engine Parquet profiles.** No dependency changes. The owner approved T009-B and retained SQLGlot, DuckDB and independent sibling diagnostics. Plan remains open. Requirements A03, A05, B05–B07, C02 and D03. [Protocol](../docs/planning/feasibility-experiments.md#4-typed-file-and-population-validation)

## Tested input contract

- A manifest maps each required relation to one local file and an ordered column schema. Relation and column names use ASCII letters, digits and underscores with a leading letter or underscore. Mapping must be exact. Case-insensitive name collisions, file reuse, unknown key names and nonmatching snapshot labels are rejected.
- CSV uses UTF-8 without BOM, commas, double-quoted fields with doubled quotes for escapes, and an exact header. Leading zeros in VARCHAR and empty strings are preserved. The default reserved NULL marker is `__NULL__`. The manifest can select another nonempty marker. Quoted and unquoted marker values both mean NULL. A marker that also occurs as a literal value must be replaced with an unambiguous marker. Embedded newlines remain in text fields.
- Supported CSV types are VARCHAR, DECIMAL(p,s) up to precision 38, DATE in `YYYY-MM-DD` form and timezone-free TIMESTAMP in `YYYY-MM-DD HH:MM:SS[.ffffff]` form. Decimal input uses base-ten digits with an optional sign and a fractional part. Excess precision or scale fails before insertion. DuckDB applies the declared scale. Invalid dates, timestamp offsets and fractions longer than six digits are rejected.
- The Parquet check requires exactly matching column names, order and DuckDB logical types. Parquet uses native NULLs. The same DuckDB version wrote the files from independent typed values and read them back. This verifies the tested round trip. Other writers, timezone-annotated inputs, nested data and broader schema compatibility remain unverified.
- Every file validates before the probe exposes a read-only snapshot. A malformed file rejects the batch, including files already examined. Duplicates are retained. Key frequency and NULL counts describe the supplied rows. If key or snapshot metadata is missing, the report lists the gap. User-declared completeness and matching labels remain declarations even when every file passes validation.

## Independent checks and observations

The CSV fixtures were written separately from the T009-B SQL inserts. The edge fixture has a separate literal expectation in the test. The Parquet fixtures are generated on each run from those typed reference values. [Independent tests](../tests/feasibility/test_typed_files.py)

| Check | Expected and observed |
| --- | --- |
| Warehouse, CSV and Parquet | Input 4 rows and 4 keys, output 2 rows and 2 keys. TRUE/FALSE/UNKNOWN 2/1/1. Zone A 10.00, B absent. The pre-filter comparator 26.00 reconciles to 10.00, net −16.00. |
| Sales, CSV and Parquet | 3 input and 3 joined rows. Distinct transaction keys 3 → 2. Match counts 2/0/1. North 25,000.00, UNMAPPED absent. Against the declared fixture policy of 35,000.00, net −10,000.00. The duplicate C001 mapping survives ingestion. |
| Edge values, CSV and Parquet | Five rows with keys `01` and `1` distinct and repeated twice each, one NULL key and one exact duplicate row. Empty string and NULL are distinct. Quoting preserves the comma, double quotes and embedded newline. `0.10`, `9.90`, `-0.10` and `100.00` retain scale 2. DATE, a microsecond timestamp and NULL timestamps match. |
| Partial warehouse, CSV | Removing the NULL-status record preserves the visible baseline A = 10.00. TRUE/FALSE/UNKNOWN changes to 2/1/0, B is outside the supplied population and the observed net changes to −5.00. The report labels declared partial coverage and leaves completeness unverified. |
| Missing metadata | The five edge rows load. The report withholds key statistics and lists the absent business key, snapshot and coverage. |
| Malformed inputs | Invalid UTF-8, empty file, malformed quotes, short/wide/blank rows, bad headers, invalid/out-of-range decimal values, invalid temporal values and broken Parquet fail explicitly. A malformed second file yields no snapshot. |
| Ambiguity and schema | Duplicate relation names, file reuse, missing and unexpected mappings, mismatched snapshots, nonexistent key and ambiguous columns reject. Parquet scale mismatch rejects before insertion. |

For both complete diagnostic cases and both formats, the tests compared column names, order and types, exact typed source-row bags, baseline rows, every checkpoint row bag and all other diagnostic report fields. The existing generator ran each baseline independently before and after its siblings. Missing groups and policy comparator values retained their existing T009-B interpretation.

## Commands and engineering results

Run from the repository root in PowerShell. Environment output from `& .\.venv\Scripts\python.exe -c 'import sys, duckdb, sqlglot, pytest; print(sys.version.split()[0], duckdb.__version__, sqlglot.__version__, pytest.__version__)'` was `3.13.17 2.0.1 30.40.0 9.2.0` (exit 0). Pre-run and post-run `pip check` exited 0.

| Run | Exit | Passed / failed / skipped | pytest elapsed |
| --- | ---: | --- | ---: |
| Initial typed run | 1 | 31 / 2 / 0 | 1.33 s |
| Corrected run with added Parquet parity | 0 | 37 / 0 / 0 | 1.13 s |
| Final typed run | 0 | 40 / 0 / 0 | 1.27 s |
| Final combined static, native and typed suite | 0 | 97 / 0 / 0 | 2.52 s |

The first missing-metadata test used `fetchone()` on a DuckDB relation. DuckDB 2.0.1 exposes `fetchall()` on that relation, which the corrected test uses with the same expected count. The unsupported-type test accidentally also omitted the declared key column, so the mapping error fired first. The corrected input keeps the key column and changes only its type. The production-facing acceptance criteria did not change.

The [captured final output](t009-c-test-output.txt) includes the exact commands, elapsed import timings, file SHA-256 hashes, physical bytes and decoded-row JSON sizes, loaded counts, type schemas, observed diagnostics and rejection messages. JSON byte counts measure one representation of the decoded data. They do not measure worker memory. Rejected files have no accepted rows or diagnostic results. Fixture timings reflect small trusted local samples.

## Implications

Use explicit-schema CSV as the first release candidate and carry the tested Parquet profile as a candidate pending compatibility and containment checks. Carry population limitations with each report. Matching declared labels alone cannot establish that extracts came from one production snapshot. The probe reads small trusted files and materializes rows in memory. Scale, OS isolation, upload bounds and secure public execution remain open.

Recommend experiment 5's Plan-stage containment and deployment feasibility check next, subject to owner authorization. Start with the static and fixed-evidence release profile, and assess resource and isolation requirements for any private execution preview. Experiment 3 remains conditional on authorized independent Databricks reference access.
