# T010-E-F · Generalized engine remediation

Level 3 Build record · 13 December 2026

The owner reported a separate GPT-6.2 Astra High review of the uncommitted T010-E implementation. The review recommended BLOCK on three defects and recorded a fourth defect plus a defensive verification weakness. It reported 310 existing tests passing, no confirmed critical defect and no naturally occurring incorrect baseline bag in the admitted queries tested. This session read the synthetic case ledger and independently reproduced the reported failures. The original ledger was left intact.

| Finding | Local reproduction before correction | Correction and verified result |
| --- | --- | --- |
| R-01 · High · Grain reference schema | A DATE reference containing one NULL completed as satisfied against VARCHAR and shared the correctly declared reference's digest. Empty references with zero or two declared types reached assessment. | `GrainReference` requires keyword-only `logical_types`. Validation checks schema arity, canonical types, each row's width and typed values. The declared schema must exactly match the bound output, including DECIMAL precision and scale, before execution. Wrong schemas reject even for all-NULL or empty references. The valid VARCHAR NULL case retains its existing digest. Compatible NULL references with different declared types produce different digests. |
| R-02 · Medium · Report byte cap | The 3,000-character CTE returned **5,769 bytes** at a **4,096-byte** cap. The final fallback kept the original gap ID and skipped measurement. | Every reduction is checked with the report encoder, including the final newline. The minimal envelope omits oversized gap details and keeps the original outcome and primary code. The plain and JSON-escaped CTE controls each returned **1,497 bytes** and `unsupported_binding`. Oversized ingestion controls returned **2,326** and **1,489** bytes, both classified `file_read_error`. Successful oversized evidence retained baseline verification and omission indicators. |
| R-03 · Medium · CTE modifier | Plain AS and AS NOT MATERIALIZED completed. AS MATERIALIZED was already unsupported. | SQLGlot uses `False` for NOT MATERIALIZED. CTE admission explicitly distinguishes it from absence. Both explicit modifiers are rejected before DuckDB. The shared argument helper remains available to both native adapters. Inspection of ordinary CTE, LEFT OUTER JOIN/WHERE, projection and grouping ASTs found false identifier quoting metadata. The fix is confined to the CTE modifier. |
| R-04 · Low · Display selection | Under a one-sibling budget, an omitted selection and source-only selection completed. Selecting both source and baseline output rejected with `budget_sibling_queries`. | Sibling budgets apply to generated statements. Display IDs are validated against the checkpoint graph with a separate 256-entry bound and an ID length bound of the SQL character budget plus 32. Duplicates count toward admission and display once. Omitted, partial, full and empty selections all verify the same single sibling. Actual excessive generation still rejects. |
| R-05 · Defensive verification | Changing only the bound output key slot produced a verified baseline and incorrectly attributed output to `g`. | The verifier derives the expected slot from the incoming verified key slot and projection positions, checks planner agreement, then compares key bags. Both a different-valued and a coincidentally equal-valued wrong slot produce `verification_failed`. Rename, reorder, drop, repeated projection, grouping, NULL and duplicate controls passed. |

The R-05 invariant relies on the existing incoming key slot and shared bound projection positions. A common-mode error in those bindings can still evade it. It establishes a local projection invariant for the supported primary-left-path key model. Report byte limits apply to serialized output, with process memory and computation governed separately.

## Verification

- `python -m pytest -q tests/production` · **173 passed in 33.62 s**, exit 0, including 29 new remediation cases.
- `python -m pytest -q tests/feasibility` · **166 passed in 26.44 s**, exit 0.
- Replayed the ledger's quoted CTE, pruned dependency, LEFT/INNER and exact cancellation. The separate weighted reference and all seven typed sibling bags matched. The unchanged baseline was **−0.02**, including with empty display selection. Twelve additional relational controls, the duplicate-grain rejection, two hidden-execution budget controls and ten fail-closed admission controls also passed.
- `python -m pip check` · no broken requirements. Built an offline wheel from fresh workspace scratch and installed it. Installed CLI smoke reported generalized v1.3 exit 0 with two verified rows. Static v1.0 returned exit 0 for ordinary SQL and exit 3 for the incomplete and enterprise fixtures. Static CLI runs did not import DuckDB.
- Read and manually applied the SQL golden-verification skill. Used PowerShell, Git, Python, pytest, SQLGlot, DuckDB and pip. Reviewer model settings are owner-reported. Actual implementation model and reasoning settings were not independently confirmed.

## Files and review status

### T010-E-C checkpoint closure

The owner reported a separate Astra retest with conditional approval. R-01 through R-05 passed independently, with 339 regression tests passing and no other material regression reported. The condition was R-06, preservation of the available snapshot SHA-256 in the minimal report.

Locally, the long-CTE unsupported DISTINCT reproduction returned `unsupported_binding` with the validated snapshot digest at **5,793 bytes** without the 4,096-byte cap. The capped result was **1,497 bytes** and lost that digest. The minimal constructor now carries the existing digest. The result is **1,559 UTF-8 bytes** including the newline, with the same status, code and digest as the uncapped result. Snapshot and CSV controls match the validated snapshot identity. A failed ingestion without an identity continues to report null.

The final production suite passed **174 tests in 13.21 s**, the feasibility suite **166 in 11.99 s**, and the focused remediation suite **30 in 4.69 s**. Dependency checks, offline wheel build and installation, installed generalized and static CLI smoke, and static DuckDB import isolation passed. The SQL golden-verification skill was manually applied. This session reproduced R-06 and checked the correction. Actual implementation model settings were not owner-confirmed.

T010-E implementation, review and remediation are complete for the trusted-local profile. Public execution still requires separately verified containment and hard whole-job deadlines. The R-05 shared binding assumptions and supported SQL boundaries remain as documented above.

Changed `planner_grain.py`, `diagnose_cli.py`, `generalized.py`, `planner_report.py`, `planner_sql.py` and `planner_verify.py`. Added `test_generalized_remediation.py` and updated the existing typed-reference caller in `test_generalized.py`. Updated the generalized guide, project and task status, evidence pack, capability log and model-routing record. T010-E and remediation remain unstaged at `0283fde`, pending a separate Astra retest and owner checkpoint approval.
