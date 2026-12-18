# Project state

## Preliminary setup

T001 through T004-B are complete according to the project owner. They covered environment inspection, prerequisite verification and installation, GitHub CLI troubleshooting, remote connection, and local Git initialization. [TASKS.md](TASKS.md) lists the tasks, and the [daily log](evidence/daily-log.md) preserves the owner-reported details.

## Repository and task status

- T006 completed. Git reported a successful push of `1da1267`. T007-A began on clean `main` at the same commit as the local `origin/main` tracking reference.
- Understand is complete with owner approval recorded in [PROJECT_SPEC.md](PROJECT_SPEC.md). At T008-A resumption on 13 December 2026, the working tree was clean and both local `main` and its `origin/main` tracking reference pointed to `2cec2c664bf57d1b21a503bec633bda27eea131f`. The owner reports the 8 December push.
- Plan is complete with T009-E owner approval. [Architecture](docs/planning/provisional-architecture.md) · [Supported capabilities and priorities](docs/planning/scope-priorities.md) · [Roadmap and review backlog](docs/planning/implementation-plan.md).
- Owner approved bounded [static analysis](evidence/t009-a-static.md), [native diagnosis](evidence/t009-b-native.md), [typed ingestion](evidence/t009-c-typed-files.md) and [local Profile B feasibility](evidence/t009-d-containment.md). Overall containment remains partial. Experiment 3 is deferred from the Plan critical path. [Outcome index](docs/planning/feasibility-experiments.md).
- Profile B is the public target, C the public fallback and D the no-host fallback. Profile A is disabled. The generic local debugger is P0 and loopback-bound by default. CSV is primary. Exact-schema Parquet is a conditional secondary P0 candidate.
- Render Free is the first preview candidate with a zero-spend ceiling. Check entitlements and resource fit and obtain separate deployment authorization before previewing.
- Build is complete for T011. Static and native SQL engines are feature-frozen except necessary integration, correctness and security fixes. Public worker containment, hard deadlines and target-host isolation remain outstanding shipping gates. The owner-approved T010-A checkpoint was pushed and remote CI passed after a checkout-only fixture correction. The official Test stage is pending. [Checkpoint and remote CI](evidence/t010-b-native.md#t010-a-checkpoint)
- T010-B delivered the trusted-local native baseline and checkpoint adapter. The owner-approved checkpoint `1103aed` was pushed and passed remote CI. [Git and CI evidence](evidence/t010-c-csv.md#t010-b-checkpoint)
- T010-C delivered bounded typed CSV ingestion and integrated reports for local native investigations. The owner-approved checkpoint `9a447d6` was pushed and passed GitHub Actions. Parquet remains conditional. [CSV integration evidence](evidence/t010-c-csv.md) · [T010-C checkpoint](evidence/t010-d-planner.md#t010-c-checkpoint)
- T010-D verified bounded nonrecursive CTEs, sequential INNER and LEFT JOIN checkpoints, declared output grain and a renamed six-CTE synthetic query. The owner-approved feasibility checkpoint `0283fde` was pushed and passed GitHub Actions. [Feasibility record](evidence/t010-d-planner.md) · [T010-D checkpoint](evidence/t010-e-generalized.md#t010-d-checkpoint)
- T010-E promoted the bounded trusted-local planner through typed snapshots, CSV and a CLI. It emits v1.3 generalized reports. The original comparator-backed native adapter remains available. T010-E awaits owner review. [Level 3 production record](evidence/t010-e-generalized.md)
- T010-E review and remediation are complete for the trusted-local profile. The independent retest confirmed R-01 through R-05, and T010-E-C verified the remaining snapshot digest correction. [Checkpoint closure evidence](evidence/t010-e-f-remediation.md#t010-e-c-checkpoint-closure)
- [Owner-directed Build priorities](docs/planning/scope-priorities.md#owner-directed-build-priorities--t010-a) put core interaction and evidence presentation on the P0 path. [Static review candidates](evidence/t010-a-build.md#owner-review-and-approval)

- T011 completed local Build verification for the advanced static engine at the approved T010-E checkpoint `a08b1c3`. The 232-line demo retained seven scoped findings alongside its opaque policy input. All 242 production and 166 feasibility tests passed. T011-R2 independently approved. [Level 3 evidence](evidence/t011-static-xray.md) · [Workbench contract](docs/guides/static-xray.md)

## Development environment

The owner supplied these results from earlier environment checks. Installed versions record environment availability. The T009-E decision records the selected stack.

| Item | Owner-reported result |
| --- | --- |
| Operating system | Windows 11 |
| Python | 3.13.17 available as the approved 3.13 development runtime. Python 3.15.2 remains installed. |
| pip and venv | pip 26.2.2 for Python 3.13. Both pip and venv functionality were verified. |
| Git | 2.56.0. Git Credential Manager was verified. |
| Node.js and npm | Node.js 24.22.3 and npm 11.19.1. |
| GitHub CLI | 2.106.1. The Codex terminal needed the full executable path because the install directory was missing from PATH. |
| Docker | Installation postponed. |

## Outstanding prerequisites

Render tier and zero-spend eligibility, resource fit and target-host verification remain open. Docker stays optional for the first preview candidate.

T011-F addressed all four independent static review findings. All 431 local regressions passed. T011-R2 independently approved. Checkpoint pushed after explicit owner authorization. [Remediation evidence](evidence/t011-static-xray.md#t011-f-targeted-remediation)

T012-A implemented the shared frontend during Build. The loopback application serves five routes, three existing Static X-Ray fixture exports, and the Data Debugger workspace with explicit unavailable controls. The frontend adapters consume the frozen report formats. [Level 2 frontend evidence](evidence/t012-a-frontend.md) · [Local startup](README.md#run-the-web-foundation-locally)

T012-A-C closed at `84cfb5a`. The owner approved the five screenshots, all 14 local frontend tests passed in Edge, and managed Chromium passed in [GitHub Actions](https://github.com/Shashwat1703/TraceSQL/actions/runs/49154494513). [Deferred visual improvements](evidence/t012-a-frontend.md#owner-approved-deferred-improvements)

T012-B connects the trusted local Static X-Ray editor to the frozen engine, with synchronized navigation, dependency graph, coverage and deterministic JSON export. It passed local verification and awaits owner review. [Level 3 workbench evidence](evidence/t012-b-static-workbench.md)

T012-B-P adopts the owner-approved SQL Static Analysis naming and refines Finding Details, configurable layouts, evidence exploration and investigation states. The owner testing observations and deferred user guide and guided investigations are recorded in the [usability evidence](evidence/t012-b-p-usability.md).

T012-B-F addressed the second owner acceptance session in the frontend and recorded P-21A, P-21B and P-21C as high-priority static release blockers. [Owner acceptance and release blocker evidence](evidence/t012-b-f-owner-acceptance.md)

T012-B-S corrected the three P-21 defects locally and verified structured syntax diagnostics through the static and debugger entry points. All 355 production, 166 feasibility and 32 frontend tests passed at that milestone. Subsequent independent review verified the three original inputs and identified related structural issues. [Cross-engine evidence](evidence/t012-b-s-cross-engine-correctness.md) · [Independent review](evidence/t012-b-s-r-independent-review.md)

T012-B-S-R independently verified the original P-21 cases and requested five structural corrections. T012-B-S-F implemented and verified those corrections locally. Independent re-review is pending. [Remediation evidence](evidence/t012-b-s-f-review-remediation.md)

T012-B-S-F2 addressed the three residual structural findings from T012-B-S-R2. Focused independent verification remains the backend closure gate. [Remediation evidence](evidence/t012-b-s-f2-final-remediation.m)
T012-B-S-F3 corrected the reserved and quoted relation alias diagnostics and nested grouping separator checks identified in R3. T015-R independently verified the 22 focused cases. [Remediation evidence](evidence/t012-b-s-f3-review-remediation.md) · [Independent retest](evidence/t015-r.md#sql-and-workbench-coverage)

T012-B-S-UI implements P-25 through P-29 and displays backend-provided syntax diagnostics in the editor and report summary. The owner authorized the frontend to proceed and deferred further syntax remediation. The UI changes await owner review. [Frontend evidence and captures](evidence/t012-b-s-ui.md)

T012-B is retained as a development checkpoint. Owner acceptance is deferred. Documented parser coverage limitations remain open. [Checkpoint record](evidence/t012-b-checkpoint.md)

T013-A implements the trusted-local Data Debugger with multi-file CSV configuration, typed validation, dependency and syntax navigation, and execution through the existing native comparator, CSV-native and generalized profiles. Public demo serves stored synthetic reports. Local verification is complete and owner review is pending. [Verification and captures](evidence/t013-a-debugger-frontend.md)

T013-B adds a Data Debugger result explorer for the existing report versions, with navigable CTEs and checkpoints, native comparator reconciliation, and explicit visibility of omitted or unavailable evidence. The implementation awaits owner review. [Result verification and captures](evidence/t013-b-debugger-results.md)

T013-A and T013-B are closed as a development checkpoint under T013-C. Owner acceptance is deferred. Existing bounded execution, parser coverage and public containment limitations remain open. [Checkpoint and verification](evidence/t013-checkpoint.md)

T014-B adds opt-in private feedback collection through the shared header, with retention and an owner export CLI. This is a local development checkpoint on `codex/t014-b-feedback`. Owner acceptance and hosting review remain pending. [Lifecycle evidence and screenshots](evidence/t014-b-feedback.md)

GitHub records T014-A and T014-B as merged into `main`. T015-R reviewed the uncommitted public shipping candidate. Public live analysis and deployment are on hold for runtime integrity, Linux containment and host acceptance. Integration is conditional. Both complete Edge runs reproduced a Windows loopback rejection failure. All 604 production and feasibility tests passed. The stored-only public demo is the fallback candidate. [Independent review](evidence/t015-r.md) · [Linux acceptance and rollback](docs/guides/public-shipping.md#linux-operator-checklist)

T015-F adds runtime image integrity checks, holds the public live factory, and addresses the loopback, browser, build and dependency findings. The owner approved T015 as a development checkpoint after the [focused retest](evidence/t015-f-retest.md). Public release remains on hold pending actual Linux acceptance. [Remediation evidence](evidence/t015-f.md)

T016-A extends Documentation with a beginner guide and guided synthetic investigations. The guide was verified locally in trusted-local and stored public-demo modes. [Lifecycle evidence](evidence/t016-a-user-guide.md)

The T015 checkpoint was pushed as 9f1bf00. The exact commit passed the Windows [TraceSQL verification workflow](https://github.com/Shashwat1703/TraceSQL/actions/runs/50293171743). Public release remains on hold pending Linux acceptance.

Native Codex PR review is enabled for team PRs with the GitHub App scoped to TraceSQL. The controlled regression was reproduced locally and by the existing CI, and a manual finding was published. The trial did not establish automatic bot delivery. [Setup and trial evidence](evidence/codex-pr-review.md)

The deterministic SQL PR check published advisory findings, a clean control and incomplete coverage in a hosted GitHub Actions run on synthetic PR #6. Rule and coverage policy opt-ins passed local verification. The change is proposed in draft PR #3. [SQL PR check evidence](evidence/sql-pr-check.md)
