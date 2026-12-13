# TraceSQL

TraceSQL is a proposed SQL debugging workbench for analysts and SQL validation professionals tracking down missing rows, duplicates, or unexpected metrics in complex analytical queries.

**Static SQL X-Ray** maps Databricks SQL dependencies and flags a small set of structural facts and conditional risks. The **Data-Backed SQL Debugger** has a local DuckDB adapter for typed in-memory snapshots.

Understand and Plan are complete. The first Build task delivered a local Python package and CLI. The [approved specification](PROJECT_SPEC.md), [architecture decision](docs/planning/provisional-architecture.md) and [support matrix](docs/planning/scope-priorities.md) define the release boundaries.

The public target pairs bounded Static SQL X-Ray with live diagnosis of approved synthetic scenarios. The planned generic local debugger accepts typed CSV and supported native DuckDB queries. Parquet remains conditional. Public uploads and arbitrary execution are disabled in the approved public profile.

## Run Static SQL X-Ray

Use Python 3.13 in an active virtual environment.

```console
python -m pip install .
tracesql analyze tests/production/fixtures/ordinary.sql
tracesql analyze tests/production/fixtures/incomplete.sql --json
```

The CLI is also available as `python -m tracesql.cli` with the same arguments.

| Exit | Report status | Meaning |
| ---: | --- | --- |
| 0 | `completed` | The supported checks completed. Findings are advisory and may be present. |
| 3 | `incomplete` or `unsupported` | Inspect the statement and scope gaps. Unsupported means the analyzer could assess no query region in the script. |
| 2 | `rejected` | Empty input or invalid UTF-8. Incorrect CLI usage also exits 2 and prints usage. |
| 1 | `failed` | File-read or unexpected analysis failure. |

JSON reports contain statement and scope IDs, catalog-unverified relation names, directed dependency edges, per-capability coverage and clause-level fragments. Source excerpts come from normalized input and regenerated fragments come from the parser. The report supplies statement and scope IDs for navigation and omits exact editor offsets. A completed report covers the initial checks for SELECT star, a right-side literal comparison in a LEFT JOIN's WHERE, and simple join fan-out into a projected SUM. Use the verification guidance to check applicable risks against the target catalog and data.

The report records the detected input gaps and preserves findings from independent scopes. The analyzer can associate qualified columns with source aliases. Validating catalog columns, expanding stars, broader rule coverage, executing SQL and measuring row effects require separate evidence.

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

The supported grouped profile has explicit DATE or VARCHAR groups, an exact decimal SUM, optional ordinary INNER or LEFT equality join, an optional text equality predicate, and optional ordering by all group expressions. The measure-independent profile accepts explicit columns from one table and an optional supported predicate. The native adapter checks that the original baseline and its independently generated diagnostics reconcile on the supplied population. CSV ingestion, Databricks execution, worker supervision and web access are separate Build work. [Native evidence and exact support boundaries](evidence/t010-b-native.md).

## Develop and verify

```console
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q tests/feasibility
python -m pytest -q tests/production
```

The static runtime uses SQLGlot. The native and development extras use the same DuckDB pin. See the [T010-A evidence](evidence/t010-a-build.md) for the static report contract and verification.
