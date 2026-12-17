# Generalized SQL diagnosis

Run from the repository with the native extra installed.

```console
python -m pip install ".[native]"
tracesql diagnose examples/generalized/sales.sql --manifest examples/generalized/sales.json
```

The command emits a v1.3 JSON report. The example loads two synthetic CSV files, verifies both CTE outputs and the logical JOIN, and reports **20,000.00** on 5 November and **5,000.00** on 20 November. It identifies the lost T002 bucket and the repeated T001 bucket. The declared grain is transaction date, product and territory.

## Supply CSV files

Copy the [example manifest](../../examples/generalized/sales.json) and SQL. Use paths relative to the manifest directory or absolute local paths. Each source declares a SQL relation, path, exact ordered columns with logical types, and a reserved NULL marker. Supported types are VARCHAR, DATE and DECIMAL. All files must validate before diagnostics run. A dataset label, population description and caller-declared completeness identify the extract.

- `business_key` accepts a `relation` and one VARCHAR `column`. It follows the primary left input and unique projections of that binding.
- `grain` accepts output `columns` and optional `null_policy`. The default `reject` flags NULL-containing combinations. `equal` allows one occurrence and groups NULLs for duplicate checks. An optional `reference` contains `source_id`, `population`, `types` in grain-column order, and `rows`. Use strings for non-NULL values and JSON `null` for NULL. DATE strings use ISO dates and DECIMAL strings use fixed-point notation.
- `checkpoints` accepts stable IDs from `checkpoint_plan`. Omit it to display all active checkpoints. An empty array hides their details. Supply at most 256 IDs, each no longer than the configured SQL character budget plus 32 characters. Duplicate IDs count toward the input limit and are displayed once. Selection limits displayed checkpoints, sibling SQL and checkpoint contribution detail. It preserves baseline, grain and graph coverage and executes all verification dependencies.
- `limits` can override fields on `PlannerLimits` within engineering ceilings. An accepted CSV can exceed generalized execution budgets. A `budget_*` rejection names the relevant budget. Reduce the extract, width or query workload for that budget. Checkpoint selection helps with report size.

`tracesql analyze` continues to run static analysis. `diagnose` uses exit 0 for a verified run, 2 for a rejected input or budget, 3 for unsupported SQL, and 1 for engine or verification failures. A grain discrepancy is evidence in a completed diagnostic report.

## Python interface

```python
from tracesql.generalized import BusinessKey, Grain, run_csv_generalized

# dataset is the result of tracesql.csv_ingest.ingest_csv(...)
report = run_csv_generalized(
    sql, dataset,
    business_key=BusinessKey("transactions", "tx_id"),
    grain=Grain(("tx_date", "product", "territory")),
    checkpoints=("cte:assigned/join:1", "query/output"),
)
print(report.to_json())
```

Use `run_generalized(sql, snapshot, ...)` for an existing immutable typed snapshot. The public types include `PlannerLimits`, `GrainReference` and `GeneralizedReport`. A Python grain reference uses typed tuples of strings, `datetime.date`, `Decimal` or `None`, as dictated by the verified output schema. Snapshot and CSV entry points share planning, execution and verification.

Construct Python references with `GrainReference(source_id, population, rows, logical_types=(...))`. The required `logical_types` keyword declares one canonical type per grain column in order, even for empty populations or columns containing only NULL. At binding, the declared schema must match the output columns, including exact DECIMAL precision and scale. Provenance hashes include the declared schema.

## Report v1.3

The shared envelope has mode `generalized`, schema version `1.3`, profile `duckdb-generalized-1`, status, grammar, configured budgets and coverage. Version 1.0 remains static X-Ray, 1.1 the original native adapter, and 1.2 CSV-native. JSON uses exact decimal strings and ISO dates. Serialization is deterministic and execution timing is outside the report identity.

Native, CSV-native and generalized adapters expose structured syntax diagnostics in top-level `gaps[]` using the [syntax diagnostic fields](static-xray.md#syntax-diagnostic-contract). DuckDB-mode offsets refer to the **exact submitted SQL**, including CRLF and any BOM, as recorded in provenance. Use the raw buffer for verification. The native compatibility code is `unsupported_native_query`, and generalized parsing uses `parse_failed`. Look for the additive category before treating a gap as a syntax diagnostic. An ordinary unsupported-query or binding gap can describe a valid DuckDB construct outside the execution profile.

Route new SQL entry points through `analyze`, `run_native`, `run_csv_native`, `run_generalized` or `run_csv_generalized`. The shared parser checks run before binding and query generation. The static adapter applies the Databricks star rule and maintains its own script, template and resource policies. Execution adapters validate the snapshot and single-statement profile and run the original SQL for both baselines. Preserve that input separately from generated sibling SQL. For parser or execution changes run the [cross-engine syntax corpus](../../tests/production/test_sql_syntax.py), all production and feasibility regressions, and the frontend contract suite.

| Field | Frontend use |
| --- | --- |
| `snapshot`, `snapshot_sha256`, `ingestion`, `ingestion_outcome` | Display typed population, caller-declared completeness and CSV validation. Input paths are absent. |
| `scopes`, `source_relations` | Connect each input alias to a CTE or registered relation. CTEs outside the root dependency closure are unused. |
| `checkpoint_plan` | Render dependencies. IDs use `query/…` or `cte:<declared name>/…`, with stages `source`, `right:N`, `join:N`, `where`, `pre_aggregation` and `output`. Pre-aggregation uses the verified final prefix or WHERE population. |
| `checkpoints`, `diagnostic_sql` | Display selected schemas, row counts, logical JOIN match distributions and predicate outcomes where applicable. Generated SQL is available for sibling stages. |
| `checkpoints[].business_key` | Read before and after occurrence counts and signed changes, distinct non-NULL counts, eliminated keys, newly and previously repeated keys, and a NULL bucket. `source_key_population` gives source duplicates. Grouping and lost or ambiguous projections can make attribution unavailable. |
| `baseline_verification`, `baseline`, `baseline_rows` | Distinguish verified baseline stability from failed or unassessed results. Original SQL runs before and after siblings in the same read-only transaction. |
| `contributions`, `grain` | Display exact retained amounts for groups and bound key–group buckets. Present NULL has state `null` and zero has state `value`. An absent group has no retained entry in complete evidence. Uniqueness, NULL findings, structural grouping and supplied population differences have separate fields. |
| `coverage`, `hidden_checkpoints`, `omitted_evidence_items`, `omitted_sections`, `gaps` | Distinguish checkpoint, attribution, comparator, grain and presentation coverage. Follow omission indicators. The smallest byte-budget report retains outcome, baseline verification, row count and snapshot digest. |

Incomplete extracts cannot establish production completeness. Signed occurrence changes refer to successive logical stages. Generalized numerical evidence covers retained contributions. Use `run_native` or `run_csv_native` for signed numerical reconciliation against a declared comparator in the original native profile.

JOIN distribution entries are pairs of real partner count and incoming occurrence count. Match evidence by key uses triples of business key, real partner rows and incoming rows without a partner. The right input and JOIN checkpoint schemas are separate, and NULL-extended LEFT rows do not count as real partners.

## Admitted SQL and runtime

The profile accepts one read-only DuckDB SELECT, top-level nonrecursive CTEs, named relations, repeated CTE references, explicit projections and complete explicit CTE alias lists. Joined scopes require qualified columns. JOINs use one ordinary same-type equality between the current prefix and a new right input. WHERE is VARCHAR column equality to a string literal. A grouped result projects explicit group columns in order and one aliased DECIMAL SUM. Identifiers may use plain ASCII or quoted printable ASCII without dots. Binding folds ASCII case on a discovery copy and preserves declared display names. Collisions and unresolved or out-of-scope names fail closed.

DISTINCT, nested or correlated scopes, recursive CTEs, window functions and sets are outside the profile. Checkpoints describe logical SQL populations. Databricks execution equivalence and physical order are outside coverage.

| Default budget | Limit |
| --- | ---: |
| SQL characters, tokens, syntax depth | 16,384 / 4,096 / 48 |
| Source relations, total rows, column or prefix width, text cell length | 8 / 1,000 / 32 / 1,024 |
| CTEs and JOINs per scope | 8 / 3 |
| Generated siblings and cumulative sibling SQL | 48 / 128 KiB |
| Rows per read and retained rows over the job | 2,000 / 12,000 |
| Detailed key, grain and contribution evidence items | 256 |
| Serialized UTF-8 report | 256 KiB |
| DuckDB per-statement execution setting | 2,000 ms |

DuckDB uses one thread, a 64 MiB buffer-manager limit, no temporary spill directory or external access, and disabled extension auto-loading and auto-install. Its interrupt setting applies per statement. Fetch limits apply when Python reads results, after some engine work may already have taken place. Python memory, hard whole-job deadlines and OS isolation require a supervised worker. This interface is for trusted local inputs. [DuckDB limits](https://duckdb.org/docs/current/operations_manual/limits) · [DuckDB execution settings](https://duckdb.org/docs/current/configuration/pragmas)
