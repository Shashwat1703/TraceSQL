# TraceSQL handoff

TraceSQL is a solo project for the GeeksforGeeks × OpenAI Build with Codex hackathon. The owner has professional SQL validation experience and is new to Codex, Git, and AI-assisted development. Explain decisions and Git operations in plain language.

The owner spends time breaking complex SQL scripts into pieces to find where rows disappear, duplicate, or affect metrics. The proposed workbench has two user-selectable modes. **Static SQL X-Ray** flags potential problems from SQL alone. **Data-Backed SQL Debugger** would identify required source tables and use supplied extracts to investigate the effect of supported operations. Databricks SQL is the primary target. See [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md) for the initial vision and open questions.

## Competition and deliverables

- Workshop: 6 December 2026. Duration: one month. Internal target completion: 3 January 2027.
- Official stages in order: Understand, Plan, Build, Test, Review, Document, Ship, Automate.
- Judging: Lifecycle Coverage and Depth (30), Codex Capability Use and Fit (25), Model and Reasoning-Effort Discipline (20), Working Result and Engineering Craft (15), and Problem Worth Solving and Originality (10).
- Submission requires a public GitHub repository with genuine commit history, `AGENTS.md`, tests, a Codex Evidence Pack, and a live application URL or runnable release.

## Current position and next actions

Understand and Plan are complete with owner approval. Build is in progress. [T010-A](evidence/t010-a-build.md) delivered the installable static package, JSON and human CLI, and first CI workflow. Read [AGENTS.md](AGENTS.md), [PROJECT_STATE.md](PROJECT_STATE.md), [TASKS.md](TASKS.md) and the [approved architecture](docs/planning/provisional-architecture.md) before acting.

T010-C and T010-D passed GitHub Actions on their approved commits. T010-E added trusted-local generalized snapshot and CSV diagnosis, including CTE, JOIN, WHERE and grain evidence in v1.3. The owner approved the T010-E checkpoint at `a08b1c3`. The original native adapter remains the comparator-backed path for the signature sales investigation. [Production evidence](evidence/t010-e-generalized.md) · [CLI and report guide](docs/guides/generalized-diagnostics.md)

T011-R2 independently approved and the checkpoint is closed. Both SQL engines are feature-frozen except necessary integration, correctness and security fixes. Public worker containment remains an outstanding shipping gate. Run `tracesql analyze examples/static/parcel_scorecard.sql --json` to inspect the 232-line synthetic demonstration. Exit 3 preserves the incomplete statement and seven supported findings. Use the [static workbench contract and example JSON](docs/guides/static-xray.md) for frontend integration and the [implementation evidence](evidence/t011-static-xray.md) for verification.

T012-A closed with owner visual approval and successful [GitHub Actions verification](https://github.com/Shashwat1703/TraceSQL/actions/runs/49154494513). T012-B adds live Static X-Ray for trusted local use and awaits owner review. The parcel scorecard can be loaded and analyzed in the workbench. [Startup and browser selection](README.md#run-the-web-foundation-locally) · [Level 3 evidence](evidence/t012-b-static-workbench.md)

Target B with C and D fallbacks. Render Free is the first preview candidate at zero spend. Verify the account tier, resource fit and security gates ahead of separate deployment approval. Public arbitrary SQL execution and uploads remain disabled. Experiment 3 is deferred and needs separate owner authorization. [Closeout evidence](evidence/t009-e-plan-closure.md)

T012-B-P uses the approved product names SQL Static Analysis and Finding Details. The refinement evidence includes the owner's manual observations, the panel and investigation-state changes, and the deferred user guide and guided investigations. [Usability evidence](evidence/t012-b-p-usability.md)

The owner generally accepted T012-B-F after a browser cache bypass. T012-B-S corrected the three original P-21 cases, and independent review found related structural issues. F3 remediation still awaits independent verification. The owner authorized T012-B-S-UI and deferred further syntax remediation. The frontend implements P-25 through P-29 and consumes verified syntax diagnostics through shared CodeMirror and report helpers. Owner review is next. [Acceptance evidence](evidence/t012-b-f-owner-acceptance.md) · [Frontend evidence](evidence/t012-b-s-ui.md) · [Editor contract](docs/guides/static-xray.md#syntax-diagnostic-contract)

T012-B is a development checkpoint with owner acceptance deferred and F3 independent verification pending. Review the documented syntax coverage limits before any release decision. [Checkpoint record](evidence/t012-b-checkpoint.md)

T013-A adds the local Data Debugger workspace, typed CSV setup and execution through existing v1.1, v1.2 and v1.3 report adapters. Public demo mode serves stored synthetic reports. T013-B adds result visualization for both modes. Owner review remains pending. [Workflow](docs/guides/data-debugger.md) · [Workspace evidence](evidence/t013-a-debugger-frontend.md) · [Result evidence](evidence/t013-b-debugger-results.md)

T013-C closes the development checkpoint with owner acceptance deferred. Review the [checkpoint record](evidence/t013-checkpoint.md) for verification and remaining release limitations.

## Evidence policy

Use the three evidence levels in [EVIDENCE_PACK.md](EVIDENCE_PACK.md). Prefer commits, pull requests, test results, workflow records, and original session evidence. Mark earlier setup as owner-reported and keep recommended model settings separate from confirmed actual settings. Preserve selected screenshots when useful. Exclude confidential SQL, datasets, credentials, and machine-specific paths.
