# T010-C · Typed CSV and native integration

Build continued from the owner-approved trusted-local T010-B profile. Actual model and reasoning settings were not owner-confirmed.

## T010-B checkpoint

The initial working tree contained 18 T010-B paths with an empty index. Review matched them to the approved work. A targeted credential marker and whitespace review passed, along with `pip check` and 173 regression tests. The authorized `feat: add native baseline-preserving diagnostics` commit and push advanced `main` to `1103aed0ecf2fc7e030ebcc85d05bb8f2b22b9e7`. `git ls-remote` returned that commit for `refs/heads/main`. The GitHub job ran with Python packaging and dependency checks, 120 feasibility tests in 8.20 s, 53 production tests in 3.78 s, and a passing CLI smoke. This run is for T010-B. [Remote CI](https://github.com/Shashwat1703/TraceSQL/actions/runs/49085740651)

## Interfaces and decisions

- `CsvSource` binds an explicit relation name, local regular file, ordered schema, reserved NULL marker and optional source completeness. `CsvLimits` sets the resource bounds. `ingest_csv` returns a `CsvIngestion` with validation metadata and a frozen native `Snapshot` only after every file passes. Ingestion does not import DuckDB or inspect SQL.
- Validated files allow quoted commas, doubled quotes, embedded line endings, UTF-8 and an optional initial BOM. Headers match the schema exactly. Explicit DATE and DECIMAL lexical checks reject invalid dates, excess digits after the point and exponents. VARCHAR preserves the exact text after CSV unquoting, including leading zeroes, spaces and empty strings. The exact nonempty NULL marker is reserved even in quoted fields. Nullable and repeated key values are passed to the native engine.
- `run_csv_native(sql, ingestion, business_key, comparator=...)` passes the dataset to the existing native engine. Its v1.2 report adds CSV ingestion coverage and validation, issues and provenance. Static JSON stays v1.0. Direct native JSON stays v1.1. Rejected or unreadable CSV inputs receive no native result and execution remains unassessed. Issues give the affected relation, logical record and column where known, without including invalid cell values or machine paths.
- Per-file SHA-256 is over exact bytes consumed, including BOM and line endings. The logical SHA-256 uses the existing typed snapshot identity. Typed schema, multiplicity and dataset-level population declarations remain significant, while file mapping order and row order are immaterial. The external file hashes can change even when the typed data stays the same. Source-level completeness and dataset labels are caller declarations. They cannot establish that two extracts represent the same production population.

## Resource limits

| Configurable limit | Default | Enforcement |
| --- | ---: | --- |
| Bytes per file | 8 MiB | File metadata before payload reads and byte count during streaming |
| Bytes over all files | 16 MiB | Metadata preflight and remaining dataset budget applied to each stream |
| Relations | 8 | Before filesystem inspection |
| Data rows over all files | 50,000 | Before converting or storing each excess row |
| Columns per relation | 64 | On declared schemas and while framing CSV records |
| Unicode characters per field | 16,384 | After unescaping, while the field is built, including header fields |

Reads are at most 64 KiB and can request one byte past the remaining limit to detect overflow. Metadata checks compare the opened file to preflight and detect observable changes during ingestion. The adapter hashes and decodes the same input stream, then materializes accepted typed rows in memory. It supplies CSV bounds for trusted local files. OS isolation, parser wall-clock limits, total Python memory, native join amplification and report output bounds are separate controls. Local reports can contain input SQL or baseline data. The adapter adds no raw input logging.

## Independent verification

| Synthetic case | Measured result |
| --- | --- |
| Sales from transactions and mappings CSVs | Independent typed baseline North **25,000.00**. Partner counts **2 / 0 / 1**; T001 **+10,000.00**, T002 **−20,000.00**, T003 unchanged. The supplied policy made UNMAPPED absent and the net discrepancy **−10,000.00**. |
| Complete warehouse CSV | Independent original DuckDB baseline A **10.00**. WHERE **2 / 1 / 1**, net **−16.00**. |
| Partial warehouse CSV | Same baseline A **10.00**, WHERE **2 / 1 / 0**, net **−5.00**. The omitted source row changes population evidence despite the same output. |
| Renamed projection with quoted Unicode names | The independent expected output retained a quoted CRLF and comma, an empty string and a NULL. Five input rows became three. Key `01` repeated, key `1` remained separate, and one surviving key was NULL. |

The sales and warehouse baselines were compared with original SQL on independently set up DuckDB snapshots before and after diagnostic siblings. A second invalid CSV file was rejected without entering the native engine. A hash control changed file quoting, row order, line endings, BOM and relation order while retaining typed identity. Removing one duplicate changed the typed hash.

The initial new suite passed 27 tests. An added truncated-BOM control exposed that Python's incremental `utf-8-sig` decoder buffered a partial marker at EOF and the adapter reported a missing header. Strict incremental UTF-8 with explicit removal of one complete initial BOM corrected the error. The one-byte chunk test covers split Unicode code points, split BOM bytes and quoted CRLF. Controls also cover every configured resource limit and a changed file after preflight.

- `python -m pytest -q tests/production/test_csv_ingestion.py` reported **30 passed in 2.11 s**.
- `python -m pytest -q tests/feasibility tests/production` reported **203 passed in 35.28 s**.
- `python -m pip check`, an offline wheel build, and wheel installation to ignored scratch passed. The installed wheel ran standalone CSV and static analysis without importing DuckDB, and ran a native projection when DuckDB was available.
- The static CLI smoke produced exit 0 for the ordinary case and exit 3 for both the incomplete and enterprise cases. Version and equivalence tests covered static v1.0, direct native v1.1 and CSV-native v1.2.
- A local reference check generated 200 valid records with Python's CSV writer, verified the values with its reader, and matched those values with the new parser at chunk sizes 1, 7 and 64.
- Git whitespace checks passed for tracked and new files. The index was empty. Feasibility regressions, the approved specification and CI configuration matched the T010-B checkpoint.
- The SQL golden-verification skill was manually read and applied to the independent expected rows and contributions, partial-population control and failure reruns. Automatic activation was not observed.

## Parquet and planner follow-up

Production Parquet is deferred. T009-C established exact-schema round trips with the same DuckDB writer and reader. A production extension needs independent-writer files, explicit time and null rules for accepted logical types, schema and scale mismatch controls, and resource limits that address compressed row groups and decoded size. [Parquet feasibility evidence](t009-c-typed-files.md)

The CSV adapter accepts relation sets independently of which relations a query can use. For generalized diagnosis, the planner can consume this immutable snapshot and schema catalog as-is. Its own scope graph should bind each checkpoint to the exact input relation or upstream CTE, preserve multiplicities and population limits across each JOIN, and carry user-declared expected grain as a separate comparator input. The next recommended Build task is planner feasibility on a nonrecursive CTE and then a second JOIN, with independent unchanged-baseline and per-stage elimination controls before expanding the production grammar.

## Files

Added `csv_records.py`, `csv_ingest.py`, `csv_native.py`, `test_csv_ingestion.py` and this evidence. Extracted a shared native report initializer in `native.py`. Updated the README, project state, tasks, handoff, evidence pack, T010-B checkpoint record and capability log. T010-C is uncommitted.
