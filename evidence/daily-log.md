# Daily evidence log

## Earlier setup — owner-reported

The owner supplied these summaries from earlier sessions. Dates and original session records were not provided for these entries.

| Task | Reported result |
| --- | --- |
| T001 | Verified Git, Python, pip, Node.js, and npm availability. Identified missing GitHub CLI, Docker, and repository configuration. |
| T002 | Checked Windows version information and Git Credential Manager availability. Recommended Python 3.13. WinGet was inaccessible from the restricted terminal. |
| T003 | The owner installed Python 3.13.17 and GitHub CLI 2.106.1 manually. pip and venv were verified for Python 3.13, and previous Python installations were preserved. |
| T003-A | Found that the GitHub CLI directory was missing from the Codex terminal's PATH. Verified execution using the full executable path, without changing PATH permanently. |
| T004 | Initial GitHub API checks failed under restricted network access. |
| T004-A | Narrowly scoped additional permissions allowed verification of GitHub authentication and access to the empty remote repository. |
| T004-B | Initialized local `main`, configured repository-local Git identity, and set `origin`. No commits or pushes were performed. |

## T005 — Minimal Project Foundation

Level 2 — Significant. Complete on 8 December 2026. The starting Git status showed an empty working tree and no commits on `main`. T005 created and verified the 11 requested files.

- Checked that the five judging weights total 100 and that the eight official lifecycle headings are in order and marked pending.
- Reviewed the documentation for consistent project status and approval instructions. Application implementation remains pending, and technical choices remain open. Local Markdown links resolve, and the scan found no machine-specific paths or recognizable credential patterns.
- Used `git check-ignore` to verify that sample private and generated paths are ignored and that project documentation, tests, and public evidence remain visible to Git.
- `git status --short --branch --untracked-files=all` showed all 11 files as untracked and no commits on `main`.

## T006 — Initial Foundation Commit and Push

Level 2 — Significant. In progress on 8 December 2026. The owner approved the initial commit and push, and confirmed the actual model settings for T001 through T006. Confirmation of model settings is owner-reported. The current session can independently verify only the Git commands and repository results recorded below.

- Before changes, verified the current branch was `main`, the tree contained the 11 foundation files, and `origin` pointed to the configured TraceSQL GitHub repository.
- Reviewed all 11 foundation files for credentials, machine-specific paths, confidential employer information, lifecycle claims, premature technical choices, and contradictory instructions. Record any findings before staging.
- Updated model settings and project progress. Stage only the 11 files listed in the T005 request, inspect the staged file list and diff, then commit using the task's specified message.
- T006 completion, from the prior chat: Git reported a successful push of `1da1267` and configured upstream tracking. A separate remote lookup failed on DNS. The working tree was clean.

## T007-A — Independent investigation, 8 December 2026

Understand is in progress. Checked the clean starting tree and matching local branch and tracking reference. Reviewed project records and primary public sources with the existing web tool. No additional permission requests were needed. Dequery's indexed vendor excerpt was readable but its direct page body was unavailable. The [investigation](../docs/discovery/problem-analysis.md) records competitor overlap, 19 synthetic scenarios, limitations and questions for owner review. No SQL or product was executed.

## T007-B — Owner clarification, 8 December 2026

Reviewed the owner's synthetic sales example and derived per-transaction contributions from the supplied values. Read the publisher's SQL Visual Debugger listing and the DeSQL authors' repository via the existing web tool. No additional permissions were requested. Neither product nor SQL was executed. The [feedback record](../docs/discovery/owner-feedback.md) records 16 expanded areas and proposed evaluation criteria. Understand remains in progress pending owner review.

## T007-C — Final requirements consolidation, 8 December 2026

Read the project instructions, status and discovery records and checked Git status before editing. The owner accepted T007-A and T007-B. Consolidated the owner's fixture policy, requirements classes and evaluation measures in [PROJECT_SPEC.md](../PROJECT_SPEC.md). The expected North and UNMAPPED totals are 15,000 and 20,000. The defective join's expected North total is 25,000. These figures come from arithmetic on the supplied fixture. No SQL execution or productivity benchmark was performed. Understand awaits final owner approval.

## T007-D — Understand approval and Git checkpoint, 8 December 2026

The owner approved PROJECT_SPEC.md and T007-A through T007-C for closure of Understand. Final consistency review found all 16 required sections, 25 unique IDs, intact discovery traceability, valid local links and no architecture or stack decision. Independently recalculated the fixture: source total 35,000, defective joined total 25,000, North expected 15,000, UNMAPPED expected 20,000, and signed discrepancy −10,000. No SQL was run. Owner approval and model settings are owner-reported. The specification, project status and evidence records now mark Understand complete and Plan next, pending. T008 has not started.

## T008-A — Independent technical and architecture evaluation, 13 December 2026

Level 2 — Significant. At resumption, `git status --short --branch` returned `## main...origin/main`. `git rev-parse HEAD refs/remotes/origin/main` returned `2cec2c664bf57d1b21a503bec633bda27eea131f` twice. The commit was dated 8 December, and `git remote -v` showed the TraceSQL GitHub origin for fetch and push. These observations verify the local checkpoint. The owner reports the successful push.

Reviewed the required project records and primary sources using the existing web tool. The [evaluation](../docs/planning/technical-evaluation.md) documents a decimal-division difference and the need for independent isolation. The [options](../docs/planning/architecture-options.md) compare DuckDB and Spark implementations and two public hosts. The [five protocols](../docs/planning/feasibility-experiments.md) specify expected outputs, measurements and fallbacks. No dependencies were installed, SQL executed, services provisioned, or changes committed or pushed during T008-A. Plan remains open for owner review.

Documentation verification found all 25 approved IDs in the three planning files and zero unknown IDs. An initial link check treated two heading fragments as filenames. The corrected check resolved all 56 local links, including both heading anchors. A whitespace check identified a trailing space in this log during editing. After correction, `git diff --check` exited 0. A separate whitespace scan covered the new planning files. `git diff --exit-code HEAD -- PROJECT_SPEC.md AGENTS.md docs/discovery` exited 0.

## T008-B — Provisional architecture and build plan, 13 December 2026

Level 2 — Significant. The owner reported reviewing the T008-A planning documents and provisionally accepted the general direction. At the start of T008-B, Git showed the T008-A changes in the working tree on `main`. The owner approved sibling diagnostics provisionally and asked for a reusable native debugger if translated execution cannot be validated. The [architecture](../docs/planning/provisional-architecture.md) records the resulting execution boundary and source-location policy.

Reviewed official hosting and Free Edition documentation through the web tool. Hugging Face lists a paid-plan requirement for Docker Space creation, separate from CPU Basic runtime pricing. Databricks Free Edition reference access and intended-use permission remain unconfirmed. Refined [feasibility protocols](../docs/planning/feasibility-experiments.md) to start with static analysis and two generic native cases. The warehouse expectations are hand-calculated. Dependencies, feasibility execution, app changes, provisioning and Git publication remain pending. Plan stays in progress.

Documentation verification found five protocols, all 25 approved requirement IDs, no unknown IDs and 79 resolvable local links including heading anchors. The whitespace checks passed for tracked edits and the planning files. Git confirmed no differences in the approved specification, project instructions or discovery records, and an empty staging area.

## T009-A — Static SQL feasibility experiment, 13 December 2026

Level 2 — Significant. The owner reviewed T008-B and authorized experiment 1. Existing planning edits were present at startup. Created an ignored local Python 3.13.17 venv. A default sandbox PyPI install failed to see the requested distribution. The approved scoped rerun installed SQLGlot 30.40.0, pytest 9.2.0 and their dependencies. `pip check` exited 0.

Wrote three synthetic scripts and labelled expectations before testing. The initial anchor omitted its schema, the unaliased relation template inherited a synthetic alias, and the enterprise date nodes used parser-specific names. The final combined run exited 0 with 24 passed and no skips. The enterprise report kept its two dependency gaps and a complete independent statement. The [experiment evidence](t009-a-static.md) preserves commands, fixture and output hashes, failures, observed findings and limitations. Plan remains open.

Verified all six pre-existing planning files against their starting hashes. Local link verification resolved 93 links and heading anchors. Whitespace checks passed for the tracked changes and feasibility artifacts. The approved specification and discovery records have no diff, and the staging area is empty.

## T009-B — Generic native DuckDB feasibility, 13 December 2026

Level 2 — Significant. The owner approved the bounded static gate, retained SQLGlot and deferred its improvement candidates to Build. DuckDB 2.0.1 installed in the project venv after a scoped PyPI retry. The initial native suite had six failures in partner-query generation. After correcting the AST mutation and expanding the controls, the native run passed 33 tests and the combined run passed 57. The [native evidence](t009-b-native.md) records the −10,000 sales discrepancy, −16 warehouse change, renamed case, input variations, NULL behavior, commands, timings, and replay of 35 sibling queries across nine synthetic snapshots. Plan remains open.

## T009-C — Typed file and population validation, 13 December 2026

Level 2 — Significant. The owner approved T009-B and deferred eight improvement candidates to Build. Corrected the T009-B JSON description to identify checkpoint summaries. The existing venv and pins passed dependency checks. CSV and same-engine Parquet preserved the tested schemas, populations and diagnostic outputs. The deliberately partial warehouse file kept the same baseline and changed UNKNOWN from one to zero. Final results were 40 typed tests and 97 combined, with no failures or skips. [Experiment record](t009-c-typed-files.md). Plan remains open.

## T009-D — Plan-stage containment and deployment feasibility, 13 December 2026

Level 2 — Significant. The owner approved T009-C with explicit-schema CSV primary and Parquet conditional, and deferred ten ingestion improvements to Build. The local Windows probe tested static limits, approved live synthetic variants, engine restrictions, leaf-worker timeout and scratch cleanup. The final focused and combined suites passed 23 and 120 tests. [Captured evidence and profile decision](t009-d-containment.md). Profile B is recommended pending host verification, with C and D fallbacks. Profile A remains disabled. Plan remains open.

## T009-E — Final architecture approval and Plan closure, 13 December 2026

Level 2 — Significant. The owner approved the selected architecture, Profile B with C/D fallbacks, CSV-first scope and Render Free as the zero-spend first preview candidate. Experiment 3 was deferred from the Plan critical path. Full feasibility regression passed with 120 tests. Recorded the exact Build entry task, review backlog and release gates. [Closeout checks](t009-e-plan-closure.md).

## T013-A — Data Debugger frontend foundation, 18 December 2026

Level 3 — Showcase. Read the approved references, report contracts and Static Analysis owner feedback. Implemented local typed CSV uploads, configuration validation, shared workbench controls and report-backed diagnostics through three existing adapters. Public demo uses stored synthetic reports. Local browser and engine checks passed, and the task record includes three viewport captures and the cross-workspace regression disposition. Owner review and advanced visualizations remain pending. [Implementation evidence](t013-a-debugger-frontend.md)

## T013-B — Data Debugger result visualizations, 18 December 2026

Level 3 — Showcase. Implemented the approved CTE explorer and native comparator views using the existing v1.1, v1.2 and v1.3 reports. Captured three viewport sizes and checked omitted evidence, grain violations, report parity, keyboard navigation, stale results and Clear Workspace. Owner review and remote CI remain pending. [Result evidence](t013-b-debugger-results.md)

## T013-C — Data Debugger development checkpoint, 18 December 2026

The owner authorized the checkpoint with acceptance deferred. Commit `a98ad9f` was pushed to `main` and [GitHub Actions](https://github.com/Shashwat1703/TraceSQL/actions/runs/50146257763) passed. Existing local regression results were reused. [Checkpoint and remaining limitations](t013-checkpoint.md)
