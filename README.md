# TraceSQL

TraceSQL is a proposed SQL debugging workbench for analysts and SQL validation professionals tracking down missing rows, duplicates, or unexpected metrics in complex analytical queries.

**Static SQL X-Ray** maps Databricks SQL dependencies and flags a small set of structural facts and conditional risks. The planned **Data-Backed SQL Debugger** will use supplied extracts to investigate what happened to the data.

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

## Develop and verify

```console
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q tests/feasibility
python -m pytest -q tests/production
```

The static runtime uses SQLGlot. The development extra also installs DuckDB for the preserved feasibility suite. See the [T010-A evidence](evidence/t010-a-build.md) for the report contract, observed verification and workflow status.
