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
