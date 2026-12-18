# TraceSQL

TraceSQL is a proposed SQL debugging workbench for analysts and SQL validation professionals tracking down missing rows, duplicates, or unexpected metrics in complex analytical queries.

**SQL Static Analysis** maps Databricks SQL dependencies and reports structural facts and conditional risks in each query scope. The **Data Debugger** can run supported native DuckDB investigations on trusted local CSV files or typed in-memory snapshots.

Understand and Plan are complete. The first Build task delivered a local Python package and CLI. The [approved specification](PROJECT_SPEC.md), [architecture decision](docs/planning/provisional-architecture.md) and [support matrix](docs/planning/scope-priorities.md) define the release boundaries.

The public target pairs bounded SQL Static Analysis with live diagnosis of approved synthetic scenarios. The local Python adapter accepts typed CSV and supported native DuckDB queries. Parquet remains conditional. Public uploads and arbitrary execution are disabled in the approved public profile.

## Run the web foundation locally

Use Python 3.13 in an active project virtual environment.

```console
python -m pip install -e ".[web]"
tracesql-web --port 8000
```

Open the local workbench and choose SQL Static Analysis or Data Debugger. Static Analysis accepts Databricks SQL and includes the parcel scorecard example. Use Analyze SQL to inspect dependencies, findings and coverage or to export the report. [Local workbench](http://127.0.0.1:8000)

In Data Debugger, select a synthetic example or enter one supported DuckDB SELECT. Choose or drop CSV files, map each file to a detected source, and declare each column type, the NULL marker and population completeness. Select the diagnostic profile and any key, output grain or reference it supports. Choose **Validate Configuration**, then **Run Diagnostics**. [Data Debugger workflow and limits](docs/guides/data-debugger.md)

Run the frontend suite in an installed Microsoft Edge browser with Playwright by setting `TRACESQL_TEST_BROWSER=msedge` in the process environment. GitHub Actions selects Playwright-managed Chromium with `TRACESQL_TEST_BROWSER=chromium` and provisions it using `python -m playwright install chromium`.

Set `TRACESQL_WEB_MODE=public-demo` before startup to open stored synthetic reports in both workspaces. The launcher binds both modes to loopback. Local mode enables analysis, CSV uploads and Data Debugger execution.

The shipping factory serves stored synthetic reports. The live static parser is available for private Linux acceptance testing and remains disabled for public release. [Worker setup and verification](docs/guides/public-shipping.md)

The web package serves the pinned editor and graph bundle locally. To rebuild it, run `npm ci` then `npm run build` in [frontend](frontend). Python installation and browser startup use the prebuilt bundle. [Bundle licenses](src/tracesql/web/static/vendor/LICENSES.txt)

## Run SQL Static Analysis

Use Python 3.13 in an active virtual environment.

```console
python -m pip install .
tracesql analyze tests/production/fixtures/ordinary.sql
tracesql analyze examples/static/parcel_scorecard.sql --json
```

The CLI is also available as `python -m tracesql.cli` with the same arguments.

| Exit | Report status | Meaning |
| ---: | --- | --- |
| 0 | `completed` | The supported checks completed. Findings are advisory and may be present. |
| 3 | `incomplete` or `unsupported` | Inspect the statement and scope gaps. Unsupported means the analyzer could assess no query region in the script. |
| 2 | `rejected` | Empty input, invalid UTF-8, invalid grain or a resource limit. Incorrect CLI usage also exits 2 and prints usage. |
| 1 | `failed` | File-read or unexpected analysis failure. |

The synthetic parcel scorecard returns an incomplete investigation with two statements. Its templated policy relation stays unresolved. Independent scopes still identify the outer-join filter, possible amplification into SUM and other supported findings. The report supplies evidence classes, scope-specific rule states, verified source ranges where available and explicit navigation fallbacks.

Use `--grain` once per expected output dimension on a single query. The Python API accepts the same declaration through `expected_grain`. See the [workbench contract, resource limits and JSON examples](docs/guides/static-xray.md).

## Run native diagnostics from Python

Install `python -m pip install ".[native]"` in Python 3.13. Use trusted local SQL and typed input rows.

```python
from decimal import Decimal
from tracesql.native import run_native
from tracesql.native_report import Column
from tracesql.native_snapshot import Snapshot, TypedRelation

scans = TypedRelation(
    "scans",
    (Column("scan_id", "VARCHAR"), Column("zone", "VARCHAR"),
     Column("status", "VARCHAR"), Column("units", "DECIMAL(12,2)")),
    (("S1", "A", "OK", Decimal("7.00")), ("S2", "A", None, Decimal("5.00"))),
)
snapshot = Snapshot("example", "Synthetic scan rows", (scans,), completeness="complete")
report = run_native(
    "SELECT zone, SUM(units) FROM scans WHERE status = 'OK' GROUP BY zone",
    snapshot,
    "scan_id",
)
print(report.to_json())
```

The default comparison uses the population immediately before WHERE. A caller can supply explicit contributions and a source ID for a business reference via `Comparator` and `ReferenceContribution` in `tracesql.native_metrics`. Native reports preserve exact decimals as strings, dates as ISO strings, and SQL NULL as JSON null. Amounts also carry `absent`, `null` or `value` state. Unordered baseline rows are serialized in a canonical order with duplicate rows preserved.

The supported grouped profile has explicit DATE or VARCHAR groups, an exact decimal SUM, optional ordinary INNER or LEFT equality join, an optional text equality predicate, and optional ordering by all group expressions. The measure-independent profile accepts explicit columns from one table and an optional supported predicate. The native adapter checks that the original baseline and its independently generated diagnostics reconcile on the supplied population. Databricks execution, worker supervision and web access are separate Build work. [Native evidence and exact support boundaries](evidence/t010-b-native.md).

### Supply typed CSV files

```python
from pathlib import Path
from tracesql.csv_ingest import CsvSource, ingest_csv
from tracesql.csv_native import run_csv_native
from tracesql.native_report import Column

scans = CsvSource(
    "scans",
    Path("tests/feasibility/fixtures/typed/warehouse.csv"),
    (Column("scan_id", "VARCHAR"), Column("zone", "VARCHAR"),
     Column("status", "VARCHAR"), Column("units", "DECIMAL(12,2)")),
    null_marker="__NULL__",
)
dataset = ingest_csv(
    (scans,), snapshot_id="warehouse-november", population="Synthetic warehouse scan fixture",
    completeness="complete",
)
report = run_csv_native(
    "SELECT zone, SUM(units) FROM scans WHERE status = 'OK' GROUP BY zone",
    dataset,
    "scan_id",
)
print(report.to_json())
```

Declare a relation name, ordered schema and nonempty NULL marker for each file. Headers match declared names and order exactly. UTF-8 with an optional initial BOM, comma delimiters, doubled quotes and quoted multiline values are supported. Each column can carry SQL NULL. The reserved marker is matched exactly after CSV unquoting, including in quoted fields. Empty VARCHAR fields remain empty strings. Dates require `YYYY-MM-DD`. Decimals require fixed-point notation within the declared precision and scale, including the count of fractional digits as written.

`CsvLimits` defaults to 8 MiB per file, 16 MiB across all files, 8 relations, 50,000 data rows across the dataset, 64 columns per relation and 16,384 decoded characters per field. Headers count toward field and column limits. The adapter checks file metadata before loading and checks bytes again while reading. Rows are validated into memory. These trusted-local limits cover CSV parsing. SQL execution, intermediate joins, report size and OS-level resource isolation have separate requirements.

An integrated v1.2 report includes acceptance or structured errors, file hashes, the logical typed snapshot hash, population declarations and the native outcome. Native execution starts only after all files pass. Reports may contain supplied SQL and baseline values. Keep reports private when using private inputs. [CSV integration evidence and limitations](evidence/t010-c-csv.md).

### Diagnose CTEs and multiple JOINs

```console
tracesql diagnose examples/generalized/sales.sql --manifest examples/generalized/sales.json
```

The trusted-local generalized adapter verifies top-level nonrecursive CTE outputs, logical INNER and LEFT equijoin prefixes, supported WHERE, exact DECIMAL SUM and optional declared output grain. It emits a v1.3 JSON report. The original native adapter continues to support reference-backed numerical reconciliation. [CSV manifest, Python interface and report contract](docs/guides/generalized-diagnostics.md).

## Feedback storage

The shared header offers **Share Feedback**. Submissions require a configured private storage directory. [Storage, retention and owner export setup](docs/guides/feedback.md).

## Develop and verify

```console
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q tests/feasibility
python -m pytest -q tests/production
```

The static runtime uses SQLGlot. The native and development extras use the same DuckDB pin. See the [T010-A evidence](evidence/t010-a-build.md) for the static report contract and verification.

Install `.[dev,web,browser]` for the frontend tests. Use a locally installed browser with `TRACESQL_BROWSER_CHANNEL`, or install Playwright Chromium in an ignored project directory. Run `python -m pytest -q tests/frontend`. [Repository UI verification skill](.agents/skills/ui-verification/SKILL.md) · [T012-A evidence](evidence/t012-a-frontend.md)
