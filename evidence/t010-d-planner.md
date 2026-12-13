# T010-D · Deterministic diagnostic planner feasibility

Level 3 Build record · 13 December 2026 · Synthetic local DuckDB experiments

The mandatory experiments passed within the profile below. A dependency graph and a small set of logical checkpoint operators were enough to investigate a six-CTE query, including a JOIN that added occurrences, a downstream JOIN that discarded keys, and a WHERE that removed a repeated occurrence. The unchanged final output also supported a declared-grain check. The experiment lives in the feasibility suite. Production promotion requires owner review.

## T010-C checkpoint

The owner approved T010-C and authorized its commit and push. Initial `main` and `origin/main` pointed to `1103aed`; the index was empty and the working tree contained eight tracked edits and five new files. Review of all 13 paths matched the CSV implementation, native report integration, tests and project evidence. The staged whitespace check and dependency check exited 0. The local production and feasibility suites passed **203 tests in 13.75 s** before the checkpoint.

Commit `9a447d67ca7264641b0084bf32893b871ed3369c` (`feat: add typed CSV ingestion for native diagnostics`) was pushed to the existing `origin/main`. GitHub Actions completed successfully for that exact SHA. Its log reported **120 feasibility tests in 8.92 s**, **83 production tests in 4.93 s**, a successful dependency check and a passing CLI smoke step. [Remote CI run](https://github.com/Shashwat1703/TraceSQL/actions/runs/49086921431)

## Architecture decision for the experiment

| Approach | What the experiments establish | Decision |
| --- | --- | --- |
| Instrument the original query | Adding a key to DISTINCT changed two projected occurrences to four. Appending a selected column to a grouped result failed binding. Grouping by that column as well changed two groups to four and preserved the grand total. | Execute the original SQL text unchanged. |
| Generate sibling queries | Whole-CTE output siblings reuse the definition and its original alias list. Prefix siblings retain named inputs and the original supported ON/WHERE clauses. The generated queries agreed with independently specified populations. The same CTE can appear in several siblings. | Choose dependency-pruned siblings and verify each resulting row bag. |
| Materialize selected intermediate populations | In-memory result capture was sufficient on these fixtures. Creating separate intermediate relations could save repeated work, but would add lifecycle, naming, memory and equivalence checks. This experiment materialized the typed sources and captured result rows. | Defer intermediate-table caching. Consider it only with explicit bounds and independent exact comparisons. |
| Reuse the static dependency graph | Static X-Ray already uses SQLGlot scope discovery and reports dependency gaps in Databricks SQL. Its structural graph has no DuckDB snapshot column types, trustworthy source-key bindings or execution admission decisions. | Reuse SQLGlot scope discovery and the existing graph concepts. Bind native edges against the typed snapshot. Keep the static report available as complementary evidence. |

The prototype has six boundaries. SQLGlot parses one native statement and discovers scopes. The experimental binder resolves source aliases, CTE edges, column positions and key bindings against declared types. A scope plan records dependencies and operators before query generation. A generator produces one query for each selected prefix, right input, WHERE or CTE output. DuckDB executes those siblings between two runs of the original SQL on one read-only in-memory transaction. The verifier checks typed schemas, exact row bags, join multiplicities, three-valued filtering and grouped DECIMAL arithmetic. An experimental observation record carries evidence, coverage, snapshot provenance and diagnostics. Existing production report versions stay 1.0, 1.1 and 1.2.

The prototype reused native SQL clause checks and quoting, snapshot validation and materialization, typed result/schema records, snapshot fingerprints, key population summaries and exact contribution summation. The existing single-JOIN planner and three-stage key-flow routine embed the previous diagnostic shape. Generalizing those contracts requires a separate production decision. The experiment used scope-local prefixes with an explicit left input, ordered JOIN steps and an optional filter and aggregation. The steps describe **logical SQL populations**. DuckDB may reorder physical execution.

## A · Nonrecursive CTE outputs

| Scope or boundary | Expected and observed | Attribution |
| --- | --- | --- |
| `active` source → WHERE → CTE output | **5 → 4 → 4**. The output has `customer_id VARCHAR, territory VARCHAR`. Two identical C1/North occurrences, C3/South and one NULL customer survive. | The declared business key for this case lives on `sales`. |
| `mapped` sales → INNER JOIN → CTE output | **5 → 3 → 3**. The output has `transaction_id VARCHAR, territory VARCHAR, amount DECIMAL(12,2)`. T1 occurs twice, T3 once. | T2, T4 and T5 disappear at the JOIN. T1 becomes repeated. T4's NULL join value has no equality match. |
| `totals` pre-aggregation → grouped output | **3 → 2**. North **20.00**, South **5.00**, with `DECIMAL(38,2)` totals. The root projection preserves both rows. | Retained contributions reconcile to T1 **20.00** and T3 **5.00**. Source-key attribution at grouped output and downstream is unavailable. |
| Branch with explicit `shared(cid, label)` aliases | Shared **4**, northern **3**, southern **1**, paired **3**. Paired has two `(C1, NULL)` rows and one `(NULL, NULL)`. The independent `unused` CTE appears in the plan and receives no diagnostic queries. | C1 occurs twice; one NULL key is reported as a bucket. `customer_id` follows the explicit CTE alias `cid`. |
| Two references to one CTE in the same JOIN | Four C1/C1 rows, one C3/C3 row and one NULL/NULL row. The generated sibling includes the CTE definition once and preserves both references. | C1 goes from two incoming occurrences to four. Two NULL join keys do not form an equality match. |

This generated example was executed and matched a separately authored reference for the branching result.

```sql
WITH "shared"("cid", "label") AS (
    SELECT "customer_id", "territory" FROM "customers" WHERE "status" = 'Active'
), "northern" AS (
    SELECT "cid" FROM "shared" WHERE "label" = 'North'
), "southern" AS (
    SELECT "cid" FROM "shared" WHERE "label" = 'South'
), "paired" AS (
    SELECT "n"."cid", "s"."cid" AS "other"
    FROM "northern" AS "n" LEFT JOIN "southern" AS "s" ON "n"."cid" = "s"."cid"
)
SELECT * FROM "paired"
```

The baseline reference for the chain used a flat customer/sales query. The branching reference used an independently written scalar lookup on the synthetic southern mapping. The verifier also compared every source, right input, join, WHERE and output checkpoint with hand-labelled typed tuples and names. Nested, correlated and shadowing queries were boundary cases and were rejected before DuckDB execution.

## B · Sequential JOIN checkpoints

The fixture uses a delivery business key, including a duplicate source key F and one NULL business key. The first JOIN matches tags and the second JOIN matches zone permits.

| Logical checkpoint | Rows | Distinct non-NULL keys | NULL business-key rows | Verified change |
| --- | ---: | ---: | ---: | --- |
| Deliveries | 8 | 6 | 1 | F already has two occurrences. |
| LEFT JOIN tags | 10 | 6 | 2 | A becomes repeated. Two incoming rows have no partner and survive with NULL right fields. Partner distribution per incoming occurrence is 0 × 2, 1 × 4, 2 × 2. |
| INNER JOIN permits | 8 | 4 | 2 | B and E disappear while A and F remain repeated. Partner distribution is 0 × 2, 1 × 8. The source and this checkpoint each have eight rows and different key populations. |
| WHERE flag = 'Y' | 5 | 3 | 1 | Five TRUE, two FALSE, one UNKNOWN. D disappears and A drops to one occurrence. F still has two. |
| SUM by zone | 1 | Unavailable | Unavailable | z1 **19.00**, from A **10.00**, C **5.00**, F **2.00** and the NULL key bucket **2.00**. |

Each JOIN had one NULL equality value on each input. Replacing the first LEFT JOIN with INNER in a valid lookalike gives **8 → 8** in that one step. D and E disappear while A and the NULL business-key bucket gain an occurrence each. Both full queries return z1 **19.00**. The exact checkpoint bags catch the difference. A separate DATE and DECIMAL equijoin control reconciled a `DECIMAL(38,2)` sum of **99999999999999999999999999999999999.11** from two contributions. These observations establish multiplicity and explain timing within the logical query. A business defect judgment depends on the declared intent.

## C · Declared output grain

The reference grain is `quarter, entity_id, product_id`. Checks use the actual output columns and rows, irrespective of whether the caller supplied a source business key. The default NULL policy labels any NULL-containing grain combination a violation. The explicit `equal` policy treats NULL as equal for combination counting and allows one occurrence. Duplicate combinations violate either policy.

| Control | Observed result |
| --- | --- |
| Additional `channel` grouping | The correct total **25.00** is split across five output rows. `(Q1,E1,P1)` and `(Q1,E2,NULL)` each occur twice. |
| Desk-only WHERE | Three unique output combinations under `equal`. The output total **18.00** differs from the independently established **25.00** reference. |
| Additional `cohort` grouping | The data maps each grain combination to one cohort. Three combinations stay unique and total **25.00**. The additional dimension is a structural observation. |
| Missing `product_id` | The column is absent from both output and GROUP BY. The grain check reports the missing field and the structural grouping difference. |
| Incomplete population | Source metadata says partial. The no-reference result reports no population comparison. With a supplied reference, `(Q1,E1,P9)` is missing from the output and `(Q1,E1,P2)` is extra relative to that reference. |
| NULL policy | The grouped output contains one `(Q1,E2,NULL)`. The default policy reports a violation. The explicit `equal` policy accepts the single occurrence and retains the NULL count. |

Grouping comparisons use the names of a supported outer GROUP BY projection. Outer projections of upstream grouped results still receive row-based grain validation. Structural grouping through arbitrary derived expressions is outside this experiment. Exact-measure expectations in these controls belong to the fixture oracle.

## D · Combined enterprise query

Three independently populated source tables feed six CTEs. The two branches feeding the LEFT and INNER joins are `catalog` and `eligible`. Source, intermediate and final rows were hand-labelled before inspecting generated output. The independent final reference used a flat product-map query with an approval EXISTS and produced the same typed row bag.

| Checkpoint | Rows | Verified observation |
| --- | ---: | --- |
| Ledger | 7 | Six posted events and one draft. |
| `posted` | 6 | WHERE removes L5. |
| `catalog` | 6 | P1 has two flags and one catalog row has a NULL matching value. |
| `mapped` LEFT JOIN | 7 | L1 becomes repeated. L4 and L7 survive with NULL right fields. |
| `eligible` | 1 | E1 passes the approval WHERE. |
| `permitted` INNER JOIN | 6 | L2 disappears. L1 is still repeated. The row count is back to six, with changed contributors. |
| `filtered` WHERE | 3 | Three TRUE, one FALSE and two UNKNOWN. L4 and L7 disappear and L1 goes back to one row. |
| Outer aggregation | 3 | `(Q1,E1,P1,10.00)`, `(Q1,E1,P3,5.00)`, `(Q1,E1,P5,NULL)`. Source-key contributions reconcile to L1, L3 and L6. The declared grain is satisfied. |

The same independent comparisons passed after renaming all three source relations, all six CTEs and several columns, including the source key and every grain dimension. No diagnostic code changed. This generated `mapped` prefix shows the upstream pruning. The approval branch and all downstream CTEs are absent from this sibling.

```sql
WITH "posted" AS (
    SELECT "id", "quarter", "entity", "product", "amount"
    FROM "ledger" WHERE "state" = 'posted'
), "catalog" AS (
    SELECT "sku", "flag" FROM "product_map"
)
SELECT "s"."id" AS "s.id", "s"."quarter" AS "s.quarter", "s"."entity" AS "s.entity",
       "s"."product" AS "s.product", "s"."amount" AS "s.amount",
       "c"."sku" AS "c.sku", "c"."flag" AS "c.flag"
FROM "posted" AS "s" LEFT JOIN "catalog" AS "c" ON "s"."product" = "c"."sku"
```

## Independent correctness and boundaries

- The original native SQL is executed byte for byte before and after the siblings. The core fixture tests use a separately populated DuckDB connection, run the handwritten reference SQL, execute every generated sibling and rerun the original. Hand-labelled typed bags and schemas include duplicates. Key-change sets, match histograms, NULL effects and retained group contributions have independent expected values. The runtime verifier reconstructs supported JOIN, WHERE and projection/SUM results from captured input rows and compares the full bags. These finite same-engine tests establish the fixture behavior.
- Five deliberately corrupted siblings were caught. Replacing LEFT with INNER dropped rows. Applying DISTINCT to a prefix lost duplicate multiplicity. Replacing a flag changed values while retaining count and schema. Casting DECIMAL to DOUBLE changed the schema. Changing an aggregate value broke the output-bag comparison. Each caused a verification failure before an observation could be returned.
- Simple DISTINCT is eligible for unchanged baseline execution. DISTINCT diagnostics and scopes that depend on them are marked unsupported. The partial case independently verified six siblings from two eligible upstream branches and executed the unchanged downstream baseline against a reference. It reported no diagnostic stages, keys or contributions inside the DISTINCT dependency chain. A standalone DISTINCT returned a stable baseline and unsupported instrumentation with zero checkpoints.
- A business key follows a unique projected binding on the primary left path. The experiment reports unavailable attribution when a projection drops it, projects it into multiple positions, encounters unsupported dependencies, or reaches a grouped output. A later column named like the original key does not restore identity. NULL and repeated source keys remain buckets, and the right-hand inputs serve as validation populations.
- An initial case probe found a schema mismatch for an uppercase reference to a lowercase physical column. DuckDB retained the bound column's declared spelling. The binder now derives plain output labels from the bound column, and a paired test verifies the schema and bag. A CTE reference whose spelling differs only by case is valid in the DuckDB control and fails closed in the prototype. Mixed-case CTE normalization needs its own evidence before promotion.
- The supported shape is one native SELECT, up to eight top-level nonrecursive CTEs, named relations, explicit projections and full unique CTE output alias lists where used. Individual JOINs use ordinary same-type equality across the existing prefix and one new input, with INNER or LEFT semantics. Joined scopes use qualified columns. WHERE is VARCHAR column equality to a string literal. Grouping projects explicit group columns in order followed by one aliased DECIMAL SUM. Unrelated admitted CTEs are excluded from diagnostic queries.
- The rejection controls cover recursive and nested scopes, shadowing, correlation, nondeterministic expressions, ambiguous input or output aliases, unresolved inputs, star projections, DISTINCT ON, USING, RIGHT and NULL-safe joins, coercing join types, OR, ordering and sets. The prototype also rejects opaque or unsupported syntax globally except for the modelled simple DISTINCT boundary. An unsafe unused CTE prevents baseline execution.

Evidence is scoped to the supplied typed snapshot. Verified counts, verified business-key buckets and verified aggregate contributions are independent claims. Structural facts include edges, clause order and grouping dimensions. An extra dimension or a nonunique match can raise a conditional risk, while a duplicate output combination or observed multiplicity is data-backed evidence. Missing attribution stays unavailable, and no reference means no completeness claim. This does not establish complete row lineage, arbitrary SQL equivalence, a business policy verdict or a Databricks execution result.

## Performance and execution bounds

Single local observation with Python **3.13.17**, SQLGlot **30.40.0** and DuckDB **2.0.1**, one engine thread. Sibling and baseline times include executing and fetching. Total time includes planning, registering and checking inputs, execution and verification. Warm-up, load and engine-specific physical work were not controlled.

| Case | Sibling queries | Sibling SQL characters | Max observed checkpoint rows | Siblings total | Baseline before / after | End to end |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Chain | 10 | 2,704 | 5 | 26.18 ms | 14.49 / 5.21 ms | 227.35 ms |
| Branch | 14 | 3,450 | 5 | 31.06 ms | 3.76 / 3.95 ms | 112.09 ms |
| Sequential JOINs | 6 | 1,131 | 10 | 13.68 ms | 5.43 / 7.00 ms | 110.24 ms |
| Enterprise | 20 | 7,854 | 7 | 65.59 ms | 8.62 / 7.98 ms | 181.03 ms |

Each case adds two original baseline reads and a typed verification read per registered relation. In the enterprise case, `posted` and `catalog` each appeared in 11 sibling statements. In the branch case, `shared` appeared in 12. The counts measure repeated exposure to upstream work, with physical computation decided by DuckDB. The LEFT JOIN expanded 8 → 10 rows in the sequential case and 6 → 7 in the enterprise case. The separate amplification control used 90 input rows and produced a 2,025-row join, triggering the fetch cap.

Admission limits are 16,384 SQL characters, eight source relations, 1,000 source rows, 32 columns per source or prefix, 1,024 characters per source text cell, eight CTEs, three JOINs per scope and 48 generated queries. Fetching stops with an explicit unsupported result if a query exceeds 2,000 rows or cumulative retained reads exceed 12,000 rows. An eight-CTE dense graph hit the query cap before starting DuckDB. The fetch cap does not bound work inside the engine. Capturing wide rows, repeated upstream per-query work, and reporting large key maps or SQL strings would increase memory and output size. A future production candidate should support selected checkpoints and cap serialized evidence before considering verified cache reuse. The local limits do not establish OS isolation, arbitrary public execution safety or production scale.

## Verification and compatibility

Commands used the project virtual environment. All final commands reported below exited 0, except the CLI incomplete cases whose expected exit was 3.

| Check | Observed result |
| --- | --- |
| `python -m pytest -q tests/production tests/feasibility` before the C checkpoint | **203 passed in 13.75 s** |
| `python -m pytest -q tests/feasibility/test_diagnostic_planner.py` | **46 passed in 2.20 s** |
| `python -m pytest -q tests/production` | **83 passed in 5.23 s** |
| `python -m pytest -q tests/feasibility` | **166 passed in 11.40 s**, including 120 historical cases |
| `python -m pip check` | No broken requirements |
| Production CLI smoke | Ordinary SQL exited 0 with no findings. Incomplete JSON exited 3, emitted schema 1.0 and one finding. The existing enterprise static fixture exited 3 and reported three findings. |
| Production source and configuration diff against `9a447d6` | Clean for `src`, production tests, packaging and CI configuration |

The SQL golden-verification skill was read and manually applied. The fixtures were labelled independently, paired controls exercised both observations and expected gaps, and the production CLI JSON was checked. Tools were PowerShell, Git, GitHub CLI, the project Python environment, pytest, SQLGlot and DuckDB. Actual model and reasoning settings were not owner-confirmed. The runtime prototype and tests have no LLM calls.

## Promotion decision

| Capability | Result |
| --- | --- |
| Top-level nonrecursive chain, branches, reused CTE, explicit aliases and unrelated admitted CTE | PASS |
| Sequential INNER and LEFT same-type equijoin prefixes, VARCHAR equality WHERE, key/match and NULL observations | PASS |
| Exact grouped DECIMAL SUM and retained contributions across supported boundaries | PASS |
| Declared output grain, duplicate/NULL checks and supplied-reference comparison | PASS |
| Six-CTE synthetic enterprise case and renamed variant | PASS |
| Partial counts and observed keys around a simple DISTINCT dependency | PARTIAL |
| Preserving output by injecting a key into DISTINCT or a grouped SELECT | FAIL |
| Case-varied CTE references, nested/shadowed/correlated scopes and nondeterministic diagnostics | FAIL admission to the supported profile |
| UNION ALL, ROW_NUMBER ties and broader predicates | NOT ATTEMPTED |
| Cross-engine equivalence, production scale, public-execution containment and complete lineage | NOT ATTEMPTED |

Recommend a T010-E trusted-local slice that promotes explicit CTE output checkpoints, two logical INNER/LEFT equijoins, the existing simple WHERE and exact SUM, and actual-output grain checks for the tested shapes. Gate production admission on binding and resource checks and owner-approved report coverage fields. Prefer selectable checkpoint output with typed schemas, aggregate counts and key buckets, and bound SQL/evidence size. Retain fail-closed outcomes and the existing single-JOIN adapter. Consider the simple DISTINCT partial boundary as a separate promotion decision after the production report has a verified way to show a stable baseline with upstream-only evidence.

## Files

- `tests/feasibility/planner_binding.py` and `tests/feasibility/planner_probe.py` hold the isolated binder, planner, generator, execution, verifier and observation record.
- `tests/feasibility/planner_cases.py` and `tests/feasibility/test_diagnostic_planner.py` hold the synthetic SQL, hand-labelled fixture populations, independent reference checks and controls.
- This feasibility record and updates to `PROJECT_STATE.md`, `TASKS.md`, `EVIDENCE_PACK.md` and `evidence/capability-log.md` register Build progress. T010-D remains a working-tree change for owner review.
