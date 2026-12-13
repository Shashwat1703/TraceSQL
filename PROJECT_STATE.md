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

T012-A-C records owner approval of all five screenshots and the deferred visual backlog. The final local frontend run used the explicit `TRACESQL_TEST_BROWSER=msedge` setting and passed all 14 tests. Local Playwright Chromium download failed on DNS resolution. CI installs and selects managed Chromium explicitly, and its run on the pushed checkpoint is the remaining closure verification. [Checkpoint closure evidence](evidence/t012-a-frontend.md#owner-approved-deferred-improvements).
