# TraceSQL product specification

**T007-C · Understand approved by owner in T007-D · 8 December 2026**

## 1. Problem statement

An analytical query can return the expected number of rows while losing one transaction, counting another twice and reporting an incorrect KPI. To explain a discrepancy to the developer, the owner reads unfamiliar Databricks SQL, runs pieces independently and compares records at several stages. Rewriting the query for inspection takes time and can change the very behavior under investigation.

## 2. Target users and workflows

The primary evidenced user is a SQL validation professional. Their workflow moves from a symptom to a clause, affected business keys, a check of the reporting grain (what one output row represents), and evidence another person can reproduce. SQL developers, analysts and data engineers are prospective users. Their workflows and demand remain hypotheses.

**Static SQL X-Ray** serves a reviewer who has only the script. A useful session ends with an explanation of a dependency or risk and a targeted way to verify it. **Data-Backed SQL Debugger** serves a reviewer with source extracts who needs to locate a change in records or metric contributions. Either workflow can stand alone.

## 3. Product objectives

Provide deterministic, Databricks-aware SQL analysis and explain where transformations may lose, multiply or distort data. Give users evidence appropriate to their inputs and keep uncertainty visible. Identical inputs and analysis configuration should produce repeatable findings. The owner prefers a core diagnostic engine with no runtime LLM dependency. Its technical implications belong in Plan.

## 4. Product boundaries and non-goals

The register distinguishes product objectives from candidate coverage. Data-backed Databricks execution depends on feasibility. The competition allows one month and approximately 60–70 hours of owner involvement. Later choices must leave time for a working demonstration, security and correctness verification, and meaningful work across all eight lifecycle stages. Implementation order, release scope, parser, engine and architecture remain open.

## 5. Static analysis requirements

For unfamiliar scripts, identify the relevant statement, nested scope, expression and resolvable dependencies. Distinguish physical source relations from CTE names, aliases and derived tables. A view, unresolved identifier or template can put physical inputs beyond what the text establishes. Preserve useful findings in independent scopes and disclose the effects of unsupported syntax or missing context on dependent scopes.

**Finding content.** Give the relevant SQL fragment and location, potential consequence, assumptions, verification steps and limitations. Record severity (impact if the condition holds), confidence (support for this finding) and evidence classification separately. A potentially severe condition can have uncertain applicability. A reviewable diagnostic should say which result would support or weaken the hypothesis.

## 6. Data-backed debugging requirements

Discover candidate source relations, suggest columns and extraction queries, map files to sources and validate available types, business keys, parameters, snapshot and coverage. Users may also supply expected grain and business results. Missing metadata narrows the claims available. For example, a file without a stable row identity may still support a multiplicity count.

Compare logical checkpoints tied to the SQL, such as the relation entering a join and the relation entering aggregation. These describe the meaning of expressions. The production optimizer may execute different physical steps. Compare total rows, distinct keys, missing and repeated contributions, join matches and per-group metrics. Identify source records only where the inputs support their identity.

Preserve the baseline result, including duplicates, nulls and the population needed by windows, temporal joins and denominators. Evaluate a predicate alternative separately and label the change and its scope. A diagnostic export that applies the suspect inner join before inspecting the source would erase evidence of an unmatched transaction. Broaden the suggested extract or disclose uncertainty when a restriction cannot be justified.

## 7. Automation requirements

CLI and CI or pull-request reporting are candidate delivery channels for Static SQL X-Ray. Findings are advisory by default. Users may explicitly configure selected rules or coverage requirements to block a change. Report incomplete or unsupported coverage distinctly from completed analysis with zero findings. The integration and enforcement mechanism remain open.

## 8. Correctness and evidence requirements

| Evidence class | What a finding can establish |
| --- | --- |
| Structural fact | The supplied statement contains a particular expression, such as an inner join on customer ID. |
| Conditional risk | Multiple matching mappings could inflate an amount. The actual match count is unknown from SQL alone. |
| Schema-dependent | A reference, type conversion or star expansion depends on specific definitions. Record whether those definitions were supplied. |
| Data-dependent | A measured effect belongs to the identified extracts, snapshot, settings and supported operation. Disclose unknown or incomplete coverage. |
| Business-dependent | A discrepancy from an expected KPI requires a declared grain and policy. Attribute the expectation to its source. |

For reproducibility, associate findings with input versions, settings, parameters and reviewable diagnostics where available. Preserve the distinction between calculated fixture expectations, actual observations on extracts, production behavior and policy judgments. Parsing a statement, translating it, executing it and instrumenting it while preserving its result require separate evidence. Cross-engine semantic equivalence requires independent reference results for the specific constructs, inputs and settings claimed.

## 9. Security and privacy requirements

Use synthetic or appropriately licensed public data for development and demonstrations. Exclude confidential employer SQL, production information, proprietary schemas and credentials. Treat SQL and uploaded files as untrusted. Default handling must avoid permanent upload retention. Verify security before exposing execution publicly. Detailed execution controls, retention periods and verification procedures await Plan.

## 10. Requirements register

IDs identify requirements across revisions. The origin column names the discovery section or owner decision. Classes express approval status and evidence obligations, without assigning delivery priority.

### A. Confirmed objectives and mandatory constraints

| ID | Requirement | Origin |
| --- | --- | --- |
| A01 | Support the two independent workflows in §2, with Databricks SQL the primary dialect. | Original problem statement, T007-B standalone X-Ray, T007-C §§2–3 |
| A02 | Produce repeatable findings with the fields in §5 and classifications in §8. Separate declared expectations from observed effects. | T007-A static boundaries, T007-B evidence, T007-C §§1–3 |
| A03 | Preserve baseline semantics during diagnosis and extraction. Disclose incomplete inputs, unsupported operations and uncertain record identities. | T007-A data-backed limitations, T007-B extract preparation, T007-C §§4–6 |
| A04 | Require independent reference evidence before claiming cross-engine equivalence. | T007-A reproduction limits, T007-C §5 |
| A05 | Apply the data-use, trust, retention and public execution constraints in §9. | T007-A candidate requirements, T007-C §6 |
| A06 | Any automated static channel defaults to advisory, supports explicit policy choices and distinguishes incomplete coverage from a clean result. | T007-B automated checks, T007-C §7 |
| A07 | Use the owner-approved sales policy solely for the synthetic reference in §11. | T007-B sales case, T007-C §1 |

### B. Candidate capabilities requiring evaluation

| ID | Capability | Origin |
| --- | --- | --- |
| B01 | Explain long scripts, nested and correlated scopes, CTEs, derived tables and source dependencies. | T007-A workflows, T007-B enterprise scripts and nesting |
| B02 | Locate statements, Databricks constructs, templates and opaque regions. Analyze independent portions conservatively. | T007-A static boundaries, T007-B partial analysis |
| B03 | Flag conditional join, composite-key, temporal overlap, NULL, cast, date and window-order risks. | T007-A catalogue, T007-B expanded register |
| B04 | Examine grouping grain, arithmetic cancellation, denominators, KPI formulas and branch conditions against available types and declared rules. | T007-A catalogue, T007-B KPI investigation |
| B05 | Discover required relations and columns, suggest reviewable extracts and validate source-file mappings and metadata. | T007-A data inputs, T007-B extract preparation |
| B06 | Compare logical checkpoints, total and distinct-key counts, eliminated records, duplicates, match multiplicity and attributable source contributions. | T007-A data-backed analysis, T007-B sales reconciliation |
| B07 | Validate declared grain, reconcile signed changes by key and group, and compare bounded predicate alternatives against the baseline. | T007-B sales and what-if analysis |
| B08 | Generate targeted verification steps and reproducible diagnostic SQL linked to the original clause. | T007-A static findings, T007-B diagnostic SQL |
| B09 | Deliver repeatable static findings and coverage through CLI and CI or pull-request checks. | T007-B automation, T007-C §§2, 7 |

### C. Deferred or unsupported stronger claims

| ID | Boundary | Origin |
| --- | --- | --- |
| C01 | Universal dialect translation, execution equivalence and unrestricted enterprise script replay exceed the evidence. | T007-A dialect limits, T007-B scripts, T007-C §5 |
| C02 | Complete row provenance and production-wide conclusions from partial extracts exceed identifiable records and coverage. | T007-A provenance, T007-B extract limitations |
| C03 | Automatic business verdicts, silent ambiguity resolution, guessed template bindings and automatic repairs exceed supplied intent. | T007-B expanded register, T007-C §1 |
| C04 | Exhaustive rule coverage, competitive superiority and measured time savings are unproven. | T007-A/B market research, T007-C §§8–10 |

### D. Open technical questions

| ID | Decision or evidence needed | Origin |
| --- | --- | --- |
| D01 | Which constructs can be parsed, resolved, executed and safely instrumented? Is authorized Databricks reference execution available? | T007-A dialect limits, T007-C §5 |
| D02 | How can deterministic checks explain complex scripts without a runtime LLM, with stable locations and conservative coverage? | T007-B static X-Ray, T007-C §3 |
| D03 | Which file formats, sizes, types, keys and snapshot metadata support trustworthy extraction and identity claims? | T007-A/B extract investigations |
| D04 | What execution, resource, upload-lifetime and security controls can be independently verified before public use? | T007-B data handling, T007-C §6 |
| D05 | Which demonstrable subset and automation policies fit available time, and which comparable cases establish an evaluation baseline? | T007-B measurement, T007-C §§7–9 |

## 11. Synthetic reference expectations

**Owner-declared fixture policy.** Derive month and territory assignment from transaction date. Identical duplicate mappings count once under the policy. Flag ambiguous conflicting or overlapping valid mappings instead of silently selecting one. Route unmatched transactions to UNMAPPED. Group by Month × Product × Territory and use transaction ID to trace pre-aggregation contributions. This fixture supplies undated mapping rows: C001 → North twice and C003 → North once. Any fixture with temporal intervals must state its boundary convention explicitly.

| ID | Transaction date | Product | Customer | Source sales | Defective join matches | Defective contribution | Signed change |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| T001 | 2026-11-05 | P001 | C001 | 10,000 | 2 | 20,000 | +10,000 |
| T002 | 2026-11-12 | P001 | C002 | 20,000 | 0 | 0 | −20,000 |
| T003 | 2026-11-20 | P001 | C003 | 5,000 | 1 | 5,000 | 0 |

| Month | Product | Territory | Expected under policy | Defective inner join |
| --- | --- | --- | ---: | --- |
| 2026-11 | P001 | North | 15,000 | 25,000 |
| 2026-11 | P001 | UNMAPPED | 20,000 | Group absent |
| **Total** | | | **35,000** | **25,000** |

Three input rows become three joined rows. Distinct contributing transactions fall from three to two. The extra 10,000 from T001 and missing 20,000 from T002 reconcile exactly to **−10,000**. The policy describes the expected comparison result. Applying deduplication or adding an UNMAPPED row to the defective baseline itself would mask its effects. All figures are calculated reference expectations. SQL execution and engine validation are pending.

## 12. Acceptance criteria and success measures

These are future evaluation methods. Apply each to the capabilities actually claimed and report denominators, skipped cases and limitations.

| Evaluation | Comparison and evidence to record |
| --- | --- |
| Localization and detection (A02, B01–B04) | Prelabel synthetic defects with clause, effect and keys where knowable. Count correct detections, misses and unassessed cases. Pair each family with valid lookalikes such as guarded division or intentional allocation. Report false defect assertions separately from conditional warnings. Aim for zero definitive defect assertions on agreed valid controls. |
| Standalone static usefulness (A01, B01–B04, B08) | Withhold data. Ask a reviewer to locate a KPI, explain a dependency and choose a check that distinguishes two causes. Compare with unaided reading using the same rubric. Include a nested 200–300-line script. Require zero claims of observed row impact. |
| Sales reconciliation (A07, B06–B08) | Localize the customer join, reproduce both groups under policy, both signed errors, the unaffected control, counts and net in §11. Identify T002 using the source population. A correct grand total alone is insufficient. |
| Partial analysis and automation (A06, B02, B09) | Place an opaque construct upstream of a metric alongside an independent supported statement. Require localized gaps, limited downstream claims and retained independent findings. Check advisory defaults, selected blocking policies and distinct clean versus incomplete outcomes. |
| Baseline and reproducibility (A02–A04, B05–B08) | Compare instrumented and original outputs on identical inputs including multiplicities, values and defined ordering. Compare suggested extracts with full synthetic window and temporal cases. Report a gap if contributors differ. Repeat analysis for stable findings and have a second reviewer reproduce keys and amounts using the supplied diagnostic and settings. Record edits or missing context. |
| Security where execution is offered (A05, D04) | Before public execution, verify rejection or containment of disallowed operations and malformed or excessive inputs, isolation of submissions and enforcement of default upload expiry. Record actual results against the approved security policy. |
| Effort and time (D05) | Establish a manual baseline on comparable unfamiliar synthetic cases. Rotate case order. Measure time to correct diagnosis, total time through developer handoff including extraction, preparation time separately and manual query edits. Record incomplete cases. Compare equivalent correct outcomes. |

A **30% reduction in total investigation time** is an aspirational hypothesis. It is neither a measured result nor a release gate. The owner's one-to-five-day estimate covers the whole testing cycle and cannot substitute for a comparable baseline.

## 13. Competitive positioning

Prior discovery identified overlap with linting, parsing, plans and profiles, data tests, lineage and AI assistants. SQL Visual Debugger advertises file inputs and row tracing. DeSQL documents interactive inspection of Spark SQL subqueries or query parts. Dequery advertises intermediate inspection. Step debugging, row tracing and using extracts have established precedents.

The hypothesis is that Databricks-aware standalone risk analysis, supplied extracts, declared business grain, signed contribution reconciliation, reproducible evidence and automated static checks together improve the validator's handoff. Discovery examined publisher materials without running competitors. Dequery evidence came from an indexed vendor excerpt. The original comparisons and sources are preserved in the [independent investigation](docs/discovery/problem-analysis.md) and the [owner feedback](docs/discovery/owner-feedback.md).

## 14. Deferred claims

C01–C04 bound the public claims a demonstration could support. If independent Databricks execution is unavailable, report only syntax coverage and observed results for the actual environment and inputs tested. A dataset that reproduces a total can still contain incorrect contributors. A business conclusion requires a declared rule and evidence at its relevant grain.

## 15. Open questions for Plan

D01–D05 capture the outstanding decisions. The most consequential feasibility question is whether representative synthetic Databricks scripts have authorized, independent reference outputs and whether instrumentation preserves those outputs. Record parsing, translation, execution and instrumentation separately per construct. If reference access remains unavailable, retain a narrower claim. The owner can approve the requirements boundary while those questions remain open.

## Approval record

In T007-D, the owner approved this specification and the completed T007-A, T007-B and T007-C discovery work. Understand is complete. Approval covers the objectives, requirements boundaries, correctness constraints, synthetic reference expectations and proposed evaluation methods. Candidate capabilities remain subject to technical evaluation and prioritization during Plan. This approval does not establish technical feasibility, successful SQL execution, cross-engine equivalence or measured productivity gains.

## 16. Traceability to discovery

The [original problem statement](PROBLEM_STATEMENT.md) establishes the two workflows. [T007-A §7](docs/discovery/problem-analysis.md#7-edge-case-catalogue) supplies numbered synthetic scenarios. The [T007-B expanded register](docs/discovery/owner-feedback.md#expanded-candidate-register) supplies 16 areas and the information each requires. T007-C supplies the fixture policy, advisory defaults and evidence constraints. Earlier documents retain their historical open questions.

| Discovery coverage | Register IDs |
| --- | --- |
| T007-A 1–5: missing partners, outer filter, temporal and composite keys, offsetting multiplicity | B03, B05–B07 |
| T007-A 6–10: exclusion with NULL, missing discounts, nullable counts, line-level inflation, averaging averages | B03, B04, B06, B07 |
| T007-A 11–15: ranking ties, partition scope, date boundaries, DISTINCT and CASE precedence | B01, B03, B04, B06, B08 |
| T007-A 16–19: correlated scope, independent sampling, partial paste and identifier casts | B01–B03, B05, A03 |
| T007-B long scripts, deep nesting, dialect syntax, templates and multiple statements | B01, B02, D01, D02 |
| T007-B temporal joins, wrong grain, cancellation, division by zero, date-ID arithmetic, KPI definitions, mixed types and NULL-sensitive inequality | B03, B04, B06, B07 |
| T007-B predicate what-if, partial analysis and diagnostic SQL | B07, B02, B08, A03 |

Coverage here records consideration in discovery. Selection for implementation requires a later decision.
