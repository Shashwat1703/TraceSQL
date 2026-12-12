# TraceSQL feasibility experiment protocols

T008-B protocols with T009-E outcome index · 13 December 2026. The protocols below preserve planned thresholds and independent expectations. Observations are in the linked evidence. The [approved specification](../../PROJECT_SPEC.md) supplies the sales policy.

| Experiment | Plan outcome |
| --- | --- |
| 1 · Static parsing and dependency discovery | T009-A approved for the bounded scope. 24 tests passed, including the enterprise script. [Evidence](../../evidence/t009-a-static.md) |
| 2 · Generic baseline and contribution reconciliation | T009-B approved for the bounded native scope. 33 tests passed and 35 diagnostic queries replayed across nine snapshots. [Evidence](../../evidence/t009-b-native.md) |
| 3 · Independent Databricks comparison | Deferred by the owner. It may run under separate authorization during Build or Test. No cross-engine or Databricks execution claim. |
| 4 · Typed file and population validation | T009-C approved. 40 tests passed for CSV and the bounded same-engine Parquet round trip. [Evidence](../../evidence/t009-c-typed-files.md) |
| 5 · Containment and deployment | T009-D local Profile B feasibility approved. 23 focused tests passed. Overall containment is partial. Authorized host and OS checks remain mandatory before enabling the relevant capabilities. [Evidence](../../evidence/t009-d-containment.md) |

## 1. Static parsing and dependency discovery

**Hypothesis and dependencies · A01–A03, A06, B01, B02, B03, B08–B09, D02.** A pinned SQLGlot Databricks parser and scope walk can identify all claims in a small prelabelled corpus, survive a known independent-statement boundary and report the responsible expression and scope. Use Python, SQLGlot and pytest only. Proposed test file is `test_static.py`.

**Create and run these cases.** Supply the input schema for unqualified column tests and omit it for ambiguity controls. Use the following short script as the anchor.

```sql
WITH a AS (
  SELECT order_id, customer_id, amount, region FROM ops.orders
)
SELECT a.region, SUM(a.amount) AS total
FROM a
JOIN (
  WITH a AS (SELECT customer_id FROM ops.members)
  SELECT customer_id FROM a AS m
  WHERE EXISTS (
    SELECT 1 FROM ops.events AS e WHERE e.customer_id = m.customer_id
  )
) AS active ON active.customer_id = a.customer_id
WHERE a.amount > :min_amount
GROUP BY a.region;
SELECT * FROM {{ relation }};
SELECT i.*, 'café;literal' AS label FROM ops.independent AS i; -- ; in comment
```

1. Label statement 1's source candidates `ops.orders`, `ops.members` and `ops.events`. Outer `a` resolves to orders, inner `a` to members, and `m.customer_id` inside EXISTS to its outer scope. The join and SUM form a conditional fan-out finding. `:min_amount` is an unbound value marker. The template statement has unresolved source coverage. The final statement remains independent and reports star and `ops.independent`.
2. Create a 200–300-line variant by inserting a chain of named CTE projections between the orders source and outer query, keeping a prelabelled sequence of bindings and expected dependencies. Preserve the surrounding scopes. Use CRLF in one variant. Add independent small cases for `IDENTIFIER(:name)`, an unqualified column shared by both sides, a LEFT JOIN with a right-side WHERE comparison, and a guarded control that admits unmatched rows.
3. Compare actual statement boundaries, bindings, evidence class, coverage and clause snippets with the labels. Repeat the analyzer twice and serialize in a fixed order. Record available location precision. Capture time and parsing errors.

**Gate and fallback.** All predeclared essential sources, bindings and expressions must match. Require no inferred template values, preserved independent findings, zero observed-impact assertions from SQL alone and zero definitive false defect claims on the guarded control. Correct clause snippet and scope are sufficient. If qualification or correlation cannot be established, surface a gap and restrict dependent findings. Keep SQLGlot and fall back to a coarser location for uncertain spans. Timebox **90 minutes**, one pinned version and one focused correction, with no second parser. Keep the long fixture and advisory/coverage policy tests for Build even if the prototype gate is partial.

## 2. Generic baseline and contribution reconciliation

**Hypothesis and dependencies · A01–A03, A07, B04, B06–B08, C02–C03, D01.** One relation-agnostic generator can derive sibling join/filter/contribution diagnostics while preserving the typed baseline. Use DuckDB, SQLGlot and pytest. Use typed in-memory tables and one immutable snapshot per case. Proposed test file is `test_native_diagnostics.py`.

| Case | Input, query shape and independent expectation |
| --- | --- |
| Approved sales join | Load the two [§11 relations](../../PROJECT_SPEC.md#11-synthetic-reference-expectations) as VARCHAR identifiers, DATE transaction date and DECIMAL(12,2) amount. Run an INNER JOIN on customer ID, group by date-truncated month cast to DATE, product and territory, and SUM amount. Require 3 source and 3 joined rows, 3 → 2 distinct transaction IDs, partner counts 2/0/1 and North 25,000 with UNMAPPED absent. Compare with the independently declared policy groups North 15,000 and UNMAPPED 20,000. Signed changes +10,000/−20,000/0 reconcile to −10,000. |
| Warehouse scans, projection/filter/group with no join | Load `scans(scan_id, zone, status, units)`, with text fields and DECIMAL(12,2) units. Rows are (S1,A,OK,7), (S2,A,BAD,5), (S3,B,NULL,11), (S4,A,OK,3). Run `SELECT zone, SUM(units) AS units FROM scans WHERE status = 'OK' GROUP BY zone`. Declare scan ID as key and the complete pre-filter population as comparator. Require TRUE/FALSE/UNKNOWN counts 2/1/1, distinct keys 4 → 2, S2 and S3 absent after filtering, zone A 10 and B absent. Contributions by scan relative to the comparator are 0/−5/−11/0. Group changes are A −5 and B −11, net −16. |
| Rename and preservation controls | Rerun the warehouse case with table `intake`, columns `event_id, bay, flag, quantity` and alias `i`. Require the same counts and changes under the new names. A separate duplicate of S1 raises the zone A sum to 17 and the TRUE count to 3. Require a nonunique-key limitation on record attribution. Probe DISTINCT, star, GROUP BY and a window with tied or competing rows in the test harness. Independently run the exact SQL on the small inputs to establish row bags and check the diagnostic rejects shapes with unverified semantics. Keep window populations whole. |

**Procedure and evidence.** Run the supplied native baseline unchanged. Independently compute reference counts and totals with hand calculations or separately written checks. Run generated diagnostics with the same generator entry point and a manifest selecting each key, metric and grain. Repeat the untouched baseline. Compare column order/names/types, typed row frequencies including NULLs and duplicates, and defined ordering. Require replayable diagnostic SQL and parameters, record logical checkpoint and comparator, and keep a group-absence indicator next to any signed change. Test that hidden diagnostic IDs never enter the baseline schema.

**Gate and fallback.** Zero baseline differences. Exact agreement for both cases, the rename, declared key/group changes and gap controls. If a shape fails, narrow the grammar or fix the generator and rerun both primary cases. Independently report baseline-only or unsupported coverage where applicable. A fixture-specific sibling can help diagnose a failure but cannot pass the generic gate. Timebox **3 hours**, two primary shapes, a rename and the listed preservation controls. Record any remaining generic blocker for owner review.

Use this query as the native sales baseline. Select the projected keys and measure by binding or manifest, as with the warehouse query.

```sql
SELECT CAST(date_trunc('month', t.tx_date) AS DATE) AS sales_month,
       t.product, m.territory, SUM(t.amount) AS total
FROM transactions AS t
JOIN mappings AS m ON m.customer_id = t.customer_id
GROUP BY CAST(date_trunc('month', t.tx_date) AS DATE), t.product, m.territory
```

## 3. Independent Databricks comparison

**Hypothesis and dependencies · A03–A04, C01, D01.** A small, explicitly typed translated profile can match an independent Databricks runtime. Use the pinned local libraries and authorized personal synthetic Databricks access or owner-produced typed reference artifacts. See the [Free Edition assessment](provisional-architecture.md#optional-databricks-reference). Proposed test file is `test_reference.py`. Do not install or connect to another execution engine for this gate.

**Inputs and procedure.** Use the sales rows as inline typed VALUES/CTEs or approved synthetic tables on both engines. Run the original Databricks grouped query with `CAST(date_trunc('MONTH', tx_date) AS DATE)`, an equality join, and an explicitly cast `DECIMAL(18,2)` SUM. Add an independent query counting IDs matched with ordinary equality versus null-safe equality on text keys `'01'`, `'1'` and NULL. With one row per value on both sides, require counts 2 and 3 respectively. Use `CAST(1 AS DECIMAL(8,2)) / CAST(3 AS DECIMAL(8,2))` as a negative control. Documented Databricks and DuckDB division result types differ for direct division of decimal operands.

1. Take original SQL, schema and result export from the independent Databricks run, capturing warehouse/runtime identifier where exposed, timezone, relevant ANSI behavior, types, bindings and any inaccessible settings.
2. Generate with strict unsupported handling, validate the emitted DuckDB tree against its allowlist, and execute against identical typed inputs. Capture parse, binding, translation, target execution, reference comparison and baseline-preserving instrumentation separately. A failure or skip at one stage remains visible.
3. Compare typed results including DECIMAL precision/scale, NULLs, multiplicity, specified order and error class where applicable. Record which profiles and settings the evidence covers.

**Gate and fallback.** For enabled shapes require zero unexplained differences. The direct decimal division control must be excluded or recorded as a mismatch. Mark unavailable references or relevant unspecified settings unverified and keep the native DuckDB profile available. Avoid expanding this gate to windows, timezone-sensitive casts or vendor functions in the initial pass. Timebox **90 minutes once access exists**, with no waiting on signup during local experiments.

## 4. Typed file and population validation

**Hypothesis and dependencies · A03, A05, B05–B07, C02, D03.** The CSV loader preserves typed row bags and exposes evidence gaps. Parquet becomes eligible only after the same validation. Use DuckDB and pytest, with a trusted fixture writer for an independent Parquet encoding if available. Proposed test file is `test_typed_files.py`.

**Inputs and procedure.** Export the warehouse rows with explicit text and DECIMAL(12,2), plus a separate control containing IDs `01` and `1`, a quoted empty string, an unquoted explicit NULL marker `__NULL__`, amount `0.10`, a nullable timestamp and two identical mapping rows. Include an invalid decimal row, an ambiguous mapping, a partial snapshot and a missing-key manifest. Encode the equivalent supported values in CSV and optionally Parquet. Compare file imports with independently specified typed in-memory tables. Rerun the warehouse checkpoint report. As an extract control, filter out NULL status before uploading a copy. That changes the unknown count and requires reduced coverage.

**Gate and fallback.** Require exact schemas and typed row frequencies, including text IDs, NULL versus empty, duplicates, decimal scale and all report totals. Invalid input must fail explicitly. Every intentionally insufficient schema/manifest must raise the prelabelled rejection or limitation. Capture loaded/rejected counts, decoded size, elapsed time, errors and schema/coverage. If a format or encoding fails, restrict advertised inputs to passing explicit-schema CSV conventions and document the limitation. Timebox **75 minutes**, including at most 30 minutes for Parquet.

## 5. Containment and deployment

**Hypothesis and dependencies · A01, A05, D04–D05.** The public-profile app independently serves bounded static SQL and fixed evidence. Arbitrary execution is feasible only if a disposable worker on the intended host satisfies each denial and resource test. Use a supported Linux isolation environment or authorized private provider preview, a test-only supervisor and worker, pytest and an independent reviewer. Test the static-only profile even when execution infrastructure is unavailable. Proposed test file is `test_release_controls.py`.

**Procedure, inputs and evidence.**

1. Review effective identity, filesystem, network and process boundaries against the [execution gate](provisional-architecture.md#deployment-and-execution-gate). Confirm provider availability and an approved cost ceiling before any provisioning. Use synthetic file and controlled network canaries in the private validation environment. Verify the OS restrictions independently of the query layer. Use benign disallowed-operation categories to check read-only statement/function admission, external reads/writes, network and extension denial. Record configuration, observed outcome and applicable enforcement layer.
2. Use the normal fixtures, two separately labelled requests, one extra concurrent request, an excessive upload/output fixture, malformed data, and a bounded workload scheduled to hit the deadline. Also test child failure, disconnect and restart. Record CPU and peak total worker/instance memory, spill, admission count, output size, termination time, cleanup time, redacted logs and correct handling of the following request.
3. Starting envelope for owner review is 2 files and 5 MiB combined upload, 20 MiB decoded input, 100 displayed rows and 256 KiB output, one active execution job per instance, a 10 s worker deadline, process-tree exit within another 2 s, 1 GiB worker memory and 128 MiB scratch. Delete on completion and verify crash cleanup within 5 min. Check both cold and three warm requests for the static-only preview. Propose first usable cold report within 90 s, with a correct report each time and no endpoint that accepts arbitrary public uploads in the static release profile.

**Gate and fallback.** Require zero cross-request disclosure, zero prohibited capability use, observed hard limit enforcement and cleanup, and a successful normal request after each failure. Check capping preserves totals, or labels a computation incomplete. If any required control is unverified, keep public arbitrary execution disabled. If the public static analyzer fails its own bounds, keep only verified fixed evidence public until corrected. Budget **60 minutes** for the Plan host capability check and **2 hours** for the first authorized preview verification. A full security regression and release recheck follow during Test. Choose the public static plus runnable local route if containment needs more infrastructure than the release window supports.
