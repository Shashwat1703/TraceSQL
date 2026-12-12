# TraceSQL

TraceSQL is a proposed SQL debugging workbench for analysts and SQL validation professionals tracking down missing rows, duplicates, or unexpected metrics in complex analytical queries.

The initial vision pairs **Static SQL X-Ray**, which would flag possible issues from SQL alone, with **Data-Backed SQL Debugger**, which would use supplied extracts to investigate what happened to the data. Databricks SQL is the initial target.

Understand and Plan are complete. Build is ready. The [approved specification](PROJECT_SPEC.md), [architecture decision](docs/planning/provisional-architecture.md) and [support matrix](docs/planning/scope-priorities.md) define the release boundaries.

The public target pairs bounded Static SQL X-Ray with live diagnosis of approved synthetic scenarios. The planned generic local debugger accepts typed CSV and supported native DuckDB queries. Parquet remains conditional. Public uploads and arbitrary execution are disabled in the approved public profile.

The repository currently contains feasibility probes and synthetic regression tests. [Plan evidence and reproduction commands](evidence/t009-e-plan-closure.md).
