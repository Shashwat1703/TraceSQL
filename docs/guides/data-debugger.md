# Data Debugger

Open Data Debugger in the [local web workbench](../../README.md#run-the-web-foundation-locally). Select **Invisible JOIN error** for a short investigation or **Enterprise CTE investigation** for six CTEs and three source relations.

1. Enter one supported DuckDB SELECT. Dataset Mapping lists the detected sources. Select a dependency node to navigate to a verified SQL excerpt when available.
2. Choose or drop UTF-8 CSV files with headers. Map one file to each detected source. Open a dataset to inspect its filename, size, status, headers and first five raw rows. Each dataset can be replaced or removed independently.
3. Declare every column as `VARCHAR`, `DATE` or `DECIMAL(p,s)`. Supply a nonempty NULL marker for each file. The entire CSV cell must match the marker, even when quoted. Type validation preserves text and rejects invalid calendar dates, excess decimal precision or scale, and exponent notation.
4. Choose a profile, give the snapshot a label, and declare whether the supplied population is Complete, Partial or Unknown. Native and CSV-native require a VARCHAR business key on the left input. Generalized key attribution is optional. Declare a generalized output grain with comma-separated output column names. Grain describes which columns should be unique together after the query runs.
5. Select **Validate Configuration**, then **Run Diagnostics** when enabled. Choose **View Results** to explore the report, or **Export JSON** to save the original evidence.

Changing SQL or any dataset or settings invalidates readiness. Previous results stay hidden until you select **View Previous Results**. **Clear Workspace** clears the investigation. **Layout & Panels** restores hidden panels, adjusts sizes and resets the browser-local layout. Reloading clears local investigation data and retains layout preferences.

## Explore the results

- In a generalized report, select a CTE or a graph node to see its checkpoint evidence. The checkpoint table lists each reported stage. A JOIN compares the incoming left population with the joined output and shows right-input rows separately. Match bins count incoming rows by number of partners. WHERE retains TRUE rows and removes FALSE and UNKNOWN rows. A grouped output reports groups as a separate unit.
- In a native comparator or CSV-native report, select a pipeline stage and use **Business Keys** to review joined and retained row counts, partner matches and reported elimination stages. When complete numerical key changes reconcile the endpoints, the waterfall shows the reference, signed key changes and observed total. The **Contributions** tab also records absent and NULL amounts.
- In generalized reports, **Contributions** shows retained values by group and, where available, by business key and group. A total is shown for final non-NULL groups when the report contains the complete group detail. **Business Grain** shows uniqueness, NULL issues and reference differences when measured. Grain satisfaction applies to the declared grain and output population.
- **Final Output** shows the verified baseline and available rows. **Diagnostic SQL** shows the submitted SQL and retained generated checkpoint queries. **Coverage & Provenance** shows limitations, gaps, evidence budgets and the canonical JSON. A partial report can verify a baseline and still omit its detailed rows or checkpoint evidence.

Choose **View Configuration** or press Escape to return to the workbench. Selecting **Go to SQL Editor** from a current results view uses the verified source excerpt. Historical results keep their submitted SQL and disable the jump to the current editor.

## Profiles and references

| Profile | Supported configuration |
| --- | --- |
| Native comparator, v1.1 | Flat SELECT with zero or one supported JOIN. Supply a contribution comparator for the grouped-SUM profile. The report includes typed snapshot provenance. |
| CSV-native, v1.2 | The same native SELECT profile with CSV validation and byte provenance. A contribution comparator is optional for supported grouped SUM. |
| Generalized, v1.3 | Supported nonrecursive CTEs and sequential JOINs. Optional source key, composite output grain, NULL grain policy and typed grain reference. [Generalized report and grammar](generalized-diagnostics.md) |

For a native contribution comparator, enter JSON with a label, source identifier and reference rows. Use the query's group-column order. Use strings for non-NULL values and JSON `null` for NULL.

```json
{
  "label": "Expected synthetic contributions",
  "source_id": "synthetic-reference",
  "rows": [
    {"key": "T001", "group": ["2026-11-01", "P001", "North"], "value": "10000.00"}
  ]
}
```

A generalized grain reference declares one exact logical type per grain column. Its row order follows the declared grain. For the sales example with grain `tx_date, product, territory`, the reference can include an expected combination that the JOIN removed.

```json
{
  "source_id": "synthetic-grain",
  "population": "Expected output combinations",
  "types": ["DATE", "VARCHAR", "VARCHAR"],
  "rows": [["2026-11-12", "P001", "North"]]
}
```

## Limits and scope

| CSV resource | Server limit |
| --- | ---: |
| Mapped source relations | 8 |
| File size | 8 MiB |
| Combined size | 16 MiB |
| Data rows across the dataset | 50,000 |
| Columns per relation | 64 |
| Characters per field | 16,384 |

The Generalized profile has additional execution budgets including 1,000 source rows, 32 columns and 1,024 characters per text value. The web workspace uses the shared bounded SQL parser with a 16,384-character input cap. A CSV can validate successfully while the selected profile declines the investigation. Caller-declared completeness applies to the supplied extract. Results describe that extract and the selected comparator or grain.

Local mode accepts CSV contents through the loopback application. Each validation and run checks the supplied files again and uses request-scoped temporary files with server-assigned names. Public demo mode serves stored synthetic reports. Whole-job isolation and runtime deadlines remain release gates for public execution.
