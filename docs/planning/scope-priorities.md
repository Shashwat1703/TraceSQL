# TraceSQL scope priorities

T009-E · 13 December 2026 · Owner-approved priorities. P0 is the target MVP, P1 extends the MVP when named gates pass, and P2 is future work. The [approved requirements](../../PROJECT_SPEC.md) retain their authority.

## P0 · Target MVP

| Capability | Measurable acceptance |
| --- | --- |
| Standalone Databricks X-Ray (A01–A03, B01–B04, B08, D01–D02) | On a labeled 200–300-line synthetic script and short controls, identify all predeclared essential source bindings, scopes and clause expressions. Discover candidate physical relations through nested CTEs and derived tables, resolve qualified correlation where feasible, and surface views or ambiguous references as boundaries. Distinguish typed value markers, identifier parameters and opaque templates. Flag template-dependent gaps and keep independent supported findings. Return severity, confidence, evidence class, assumptions, consequence and a reproducible verification step. Require zero definitive defect claims on the valid controls. |
| Generic native DuckDB debugger (A01–A05, A07, B04–B08, D01, D03–D04) | User-named typed CSV inputs and supported user SQL work through the same path as the demos. Provide source/column guidance, join and WHERE checkpoints, row and distinct business-key counts, missing/duplicate keys, match multiplicity and optional declared grain plus additive contribution reconciliation. Require typed baseline equality before and after diagnostics, correct per-key and per-group results on two structurally different cases, and clear uncertainty for partial inputs. Each displayed metric names its population and comparator. Databricks execution is a conditional extension after the independent reference gate. |
| Four built-in synthetic investigations (A01–A03, A07, B03, B06–B08) | (1) Simultaneous sales row loss and duplication, live in B. (2) Warehouse WHERE and TRUE/FALSE/UNKNOWN, live in B. (3) Incomplete extracts and misleading evidence, evaluate live fixed variants and use verified evidence if live falls outside the tested profile. (4) Temporal effective-date and aggregation risks, initially a static walkthrough. Keep the execution grammar fixed to verified shapes. |
| Shared CLI and GitHub PR check (A02, A06, B09) | Achieve repeatable CLI/web findings and coverage on identical normalized inputs. Show advisory findings and incomplete coverage in a real PR run. Test explicit rule and coverage policies separately from tool failure. |
| Quality and usability (A03, A05, D04–D05) | Target 26 golden SQL cases, which represents 8 parsing/scope/template cases, 10 rule cases with valid lookalikes and 8 execution/preservation cases. Maintain a separate security regression suite. Exercise two independent web flows and a fresh install/run of the local release with a synthetic input outside the built-ins. Deliver a public URL with static analysis and verified synthetic evidence. Public arbitrary execution requires the full host containment gate. |

If time tightens, postpone the extra demo polish, advanced editor behavior and the upper case count before reducing core semantic coverage. Keep security regressions, known lookalikes, the two structurally distinct data cases and evidence reproducibility. If generic baseline preservation fails, narrow the grammar and rerun both generic cases. A fixed demo may illustrate the workflow, but it cannot count as the reusable P0 debugger.

### Owner-directed Build priorities · T010-A

P0 interaction targets are an early usable web interface with a professional SQL editor, an interactive dependency explorer, and navigation from a finding to its statement, scope and clause. The interface should make supported and unsupported coverage visible. Exact editor offsets and advanced graph interactions remain optional.

P0 evidence targets are visual checkpoint and contribution reconciliation, expandable affected business keys, and copyable diagnostic SQL for supported operations. Measure usability and productivity on comparable synthetic investigations against a manual baseline. Record task correctness, time, and where reviewers needed help. These are evaluation targets.

A measure-independent row and business-key diagnostic is a targeted P0 candidate for a simple projection/filter subset. Require independent counts and key expectations, unchanged typed baseline results, and explicit population limits before advertising support. T010-A delivers the static contract and CLI that future interfaces can consume. Execution support retains the approved feasibility boundaries.

## Support and limitations matrix

| Capability and traceability | Proven in Plan | Build target and boundary |
| --- | --- | --- |
| Databricks static (A01–A03, B01–B04, B08, D01–D02) | Labeled nested scopes, CTE dependencies, correlations and physical relations, supported risk rules and a 226-line enterprise control. [Static evidence](../../evidence/t009-a-static.md) | P0 deterministic scope/fragment findings. Clearly label opaque templates, unresolved bindings and per-rule gaps. Static analysis makes no execution or observed row-impact claim. |
| Native diagnostics (A01–A03, A07, B05–B08, D01, C02–C03) | One flat grouped SELECT from a named table with a VARCHAR business key, zero or one same-type ordinary equality INNER/LEFT JOIN, optional text-column equality to a string literal, explicit DATE/VARCHAR groups (including the tested DATE month truncation), one final DECIMAL SUM and optional ordering by all grouping keys. Use qualified columns for joins. [Native evidence](../../evidence/t009-b-native.md) | P0 reusable loopback debugger and server-owned public scenarios. Reject unsupported rewrites including DISTINCT, star, windows, nested/correlated execution, sets, multiple statements, multiple joins and complex predicates. Repeated or NULL keys limit attribution to buckets. Declare grain, scope and comparator instead of inferring policy. |
| Inputs (A03, A05, B05, D03, C02) | Explicit-schema CSV and exact-schema Parquet written and read with DuckDB. File properties, multiplicities and population declarations are distinct. [Typed evidence](../../evidence/t009-c-typed-files.md) | CSV is P0. Exact-schema Parquet is conditional secondary P0 after independent-writer and resource validation. Unsupported types, malformed files, ambiguous mappings and conflicting snapshots fail explicitly. Claims apply to the supplied population. |
| Automation (A02, A06, B09, D05) | Static probe and repeatable fixtures. | P0 shared CLI and advisory PR checks. Completed clean, incomplete and tool errors must differ. Test opt-in policy, deterministic output and a real PR check. |
| Public release (A01, A05, D04–D05) | Windows leaf-worker and engine controls with fixed live scenarios. [Containment evidence](../../evidence/t009-d-containment.md) | P0 B with C/D fallbacks and no public uploads or arbitrary execution. Finish [Build and Test gates](implementation-plan.md#preview-budget-and-release-gates). |
| Cross-engine and broader claims (A04, C01–C04, D01, D05) | No independent Databricks comparison or production assessment. | Reference experiment deferred. General SQL execution, automatic business verdicts or repairs, complete provenance and unsupported productivity claims are outside the approved release scope. |

## Static rule decision

| Family | Priority and initial detector |
| --- | --- |
| 1 · Null rejection after outer joins | **P0.** Start with a WHERE conjunct whose resolved nullable-side column is compared with a non-NULL literal or checked with IS NOT NULL. Explain how unmatched rows can be excluded. Skip uncertain bindings and unmodeled OR, function or null-safe expressions. |
| 2 · Join fan-out and downstream aggregation | **P0.** Link a supported equijoin to an additive SUM from one input. Flag possible repeated contributions if the opposite key may repeat. Use uniqueness metadata where supplied and intentional allocation as a valid control. |
| 3 · Temporal and overlapping mappings | **P1.** Recognize a scoped interval join and state the candidate endpoint convention. Overlap at an event needs complete typed intervals and data. Defer automatic repairs. |
| 4 · NULL-sensitive inequalities and NOT IN | **P0.** Report ordinary inequality on known/potentially nullable inputs and a NOT IN list with literal NULL, or a subquery with supplied nullable metadata. Explain UNKNOWN and respect recognized guards. |
| 5 · Division, cancellation and date-ID arithmetic | **P0** for a literal-zero denominator or a clearly unguarded denominator with known relevant shape. Pair with NULLIF/CASE controls. **P1** for typed date-ID heuristics. **P2** for general cancellation inference. |
| 6 · Grouping, windows and mixed types | **P0** for comparison with an explicitly declared grain in the supported aggregate shape. Extra grouping columns trigger a conditional check. **P1** for ranking order/tie and mixed-type findings with adequate metadata and verified rules. |
| 7 · Star, unsafe statements and structural risks | **P0** structural coverage for SELECT star and statements outside the execution profile, plus explicit CROSS JOIN if useful. This is input to the UI. The execution allowlist applies independently and fails closed. |

Each rule names what observation would verify or weaken it. A finite catalog supports B03–B04 and B08 while leaving exhaustive coverage outside the release claim (C03–C04).

## P1 · Advance only with evidence

- A narrowly bounded Databricks compatibility profile only after separate authorization and independent typed agreement for an enumerated subset. It is outside the verified release claim (A03–A05, B05, D01, D03).
- Extra rule shapes, simple temporal multiplicity, narrowly bounded predicate what-if and optional precise editor highlighting. Require explicit expected output and baseline-preservation tests for each (A02–A03, B03–B04, B06–B08).
- Public arbitrary-input diagnosis only with verified job containment and owner-approved hosting/spending (A05, D04). Slack in the schedule alone cannot promote it.

## P2 · Later work

General provenance across DISTINCT, windows, set operations and correlated queries, broad dialect replay, multi-statement execution, managed catalog connectivity, automatic repairs and automatic business verdicts (C01–C03). Comparative performance and productivity claims require independent measurements on comparable cases (C04, D05).
