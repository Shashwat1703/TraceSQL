# TraceSQL Codex Evidence Pack

## Lifecycle Coverage and Depth (30 points)

[T013-C development checkpoint](evidence/t013-checkpoint.md) records the T013-A and T013-B verification, deferred owner acceptance and remaining limits.

Only official stage work counts toward lifecycle coverage. Preliminary environment and repository setup is recorded in the [daily log](evidence/daily-log.md).

### Understand

Complete with owner approval in T007-D. The [T007-A investigation](docs/discovery/problem-analysis.md) and [T007-B owner clarification](docs/discovery/owner-feedback.md) provide the discovery foundation. The [T007-C specification](PROJECT_SPEC.md) maps scenarios and candidate areas to stable requirements and records the owner's fixture policy and evaluation boundaries. Approval does not establish technical feasibility, SQL execution, cross-engine equivalence or measured productivity gains.

### Plan

Complete with owner approval in T009-E. T008-A delivered the [independent evaluation](docs/planning/technical-evaluation.md) and [alternatives](docs/planning/architecture-options.md). The final [architecture decision](docs/planning/provisional-architecture.md), [release matrix](docs/planning/scope-priorities.md) and [roadmap](docs/planning/implementation-plan.md) consolidate T008-B and the feasibility results. The [experiment index](docs/planning/feasibility-experiments.md) links actual outcomes of experiments 1, 2, 4 and the local portion of 5, and records experiment 3 as deferred. [Closeout evidence](evidence/t009-e-plan-closure.md) records the final regression and repository checks. Overall containment remains partial.

### Build

T010-A delivered the installable static analyzer, versioned dependency and finding report, local CLI, SQL golden-case skill and initial CI workflow. [Build results and command evidence](evidence/t010-a-build.md).

T010-B verified untouched typed DuckDB baselines, join and WHERE checkpoints, grouped contributions, and a measure-independent projection/filter case. The T010-A GitHub run passed after preserving an embedded CSV newline at checkout. [Native Build and remote CI evidence](evidence/t010-b-native.md).

T010-C verified bounded typed CSV, logical snapshot identity, native reconciliation and population limitations through the same production adapter. The approved T010-B checkpoint passed GitHub Actions. [CSV Build and T010-B CI evidence](evidence/t010-c-csv.md).

T010-D verified dependency-pruned CTE and JOIN queries, declared output grain and exact DECIMAL contributions on synthetic DuckDB populations. The six-CTE query passed after renaming its inputs and scopes. The owner-approved T010-C commit passed GitHub Actions. [Level 3 planner and T010-C CI evidence](evidence/t010-d-planner.md).

T010-E promoted trusted-local generalized diagnostics with a v1.3 report and runnable typed CSV CLI. Independent checks verified logical checkpoint bags, baseline stability, exact contributions, grain and resource outcomes. The owner-approved T010-D commit passed GitHub Actions. [Level 3 production and T010-D CI evidence](evidence/t010-e-generalized.md).

T010-E-F reproduced and corrected four defects and one defensive verification weakness from the separate adversarial review. The corrected working tree awaits independent retest. [Level 3 remediation evidence](evidence/t010-e-f-remediation.md).

T010-E-C resolved the independent retest condition by preserving the snapshot digest within the report byte cap. All 340 local regressions passed. [Checkpoint closure evidence](evidence/t010-e-f-remediation.md#t010-e-c-checkpoint-closure).

T011 extended the production static engine with enterprise template handling, per-scope rule outcomes, declared grain, source navigation and resource budgets. The synthetic parcel report matched its hand-labelled graph and findings. T011-R2 independently approved all four targeted corrections. All 431 production and feasibility regressions passed. [Level 3 static implementation and verification](evidence/t011-static-xray.md).

T012-A implemented the loopback frontend foundation and verified the shared routes and fixture-report interactions in Playwright. [Level 2 frontend implementation and browser evidence](evidence/t012-a-frontend.md).

T012-B connected the local Static X-Ray workbench to the production static engine and verified the parcel investigation, graph, source ranges and JSON parity in Edge. [Level 3 evidence and screenshots](evidence/t012-b-static-workbench.md)

T012-B-P records the owner's manual usability review and the corresponding SQL Static Analysis refinements. [Owner observations, dispositions and verification](evidence/t012-b-p-usability.md)

T012-B-F records the second owner acceptance session, local frontend corrections and the three open static analyzer release blockers. [Acceptance evidence and browser captures](evidence/t012-b-f-owner-acceptance.md)

T012-B-S reproduced the three P-21 failures, corrected them at the parser boundary and verified report fingerprints across all four engine report versions. The original cases passed independent review. T015-R independently verified the later F3 corrections. [Level 3 cross-engine evidence](evidence/t012-b-s-cross-engine-correctness.md) · [Independent review](evidence/t012-b-s-r-independent-review.md) · [F3 retest](evidence/t015-r.md#sql-and-workbench-coverage)

T012-B-S-UI presents verified syntax diagnostics in the static editor, resolves P-25 through P-29 and records the owner's decision to defer further syntax remediation. [Frontend verification and screenshots](evidence/t012-b-s-ui.md)

### Test

T015-R independently ran the integrated regressions, portable shipping checks and F3 selection. Both complete Edge runs reproduced a Windows transport failure. Three Linux tests skipped. [Commands and results](evidence/t015-r.md#executed-checks)

### Review

T015-R holds public live security and deployment approval. Automated integration readiness is conditional. [Prioritized findings](evidence/t015-r.md#prioritized-findings)

### Document

T015-R documented Linux prerequisites, target-host acceptance, private startup, health checks, rollback and stored-only fallback. [Operator checklist](docs/guides/public-shipping.md#linux-operator-checklist)

### Ship

Pending.

### Automate

[Codex PR review trial](evidence/codex-pr-review.md) records the native app setup, controlled PRs, independent CI, and manual finding. Automatic bot delivery remains unverified.

[Deterministic SQL PR check](evidence/sql-pr-check.md) records the separate GitHub Actions check, controlled SQL fixtures, and advisory and opt-in policy verification.

## Codex Capability Use and Fit (25 points)

Use the [capability log](evidence/capability-log.md) to record the capability used, why it fit the task, and the observed outcome. Identify owner-reported entries and attach original references when available.

## Model and Reasoning-Effort Discipline (20 points)

Use the [model log](evidence/model-log.md) to record recommendations and confirmed actual settings. Include the reason for the choice or change when it is known.

## Working Result and Engineering Craft (15 points)

Static SQL X-Ray runs locally from the production package. [CLI examples and verification](evidence/t010-a-build.md). [Typed-file feasibility](evidence/t009-c-typed-files.md) links the regression output, exact diagnostic comparisons and the partial-extract control. [Containment feasibility](evidence/t009-d-containment.md) records local worker checks, the Profile B recommendation and the outstanding host gates.

Data Debugger supports live trusted-local CSV investigations and stored public synthetic reports. T013-A records engine-report parity and shared interaction regressions. T013-B records the CTE explorer, comparator waterfall, and visible partial evidence with three viewport captures. [Workspace evidence](evidence/t013-a-debugger-frontend.md) · [Result evidence](evidence/t013-b-debugger-results.md)

## Problem Worth Solving and Originality (10 points)

The [problem statement](PROBLEM_STATEMENT.md) records the owner's SQL debugging workflow and the proposed approach. Add evidence from Understand when the problem and users have been investigated.

## Evidence levels

| Level | What to preserve |
| --- | --- |
| Level 1 — Routine | A short task record. No screenshot required. |
| Level 2 — Significant | Important decisions, session references, actual verification results, and Git references when available. Screenshots are optional. |
| Level 3 — Showcase | Detailed original evidence of important lifecycle work or Codex capabilities. Selected screenshots may help. |

Prefer actual commits, pull requests, test results, workflow execution records, and original session evidence over unsupported summaries. Screenshots are optional and need not cover each prompt or response. Use only material approved for public sharing.

[T015-F public shipping remediation](evidence/t015-f.md) records the runtime integrity checks, transport regressions, dependency checks and fresh-wheel verification.

[T016-A workbench user guide](evidence/t016-a-user-guide.md) records the guide scope, targeted browser verification and representative captures.
