# TraceSQL handoff

TraceSQL is a solo project for the GeeksforGeeks × OpenAI Build with Codex hackathon. The owner has professional SQL validation experience and is new to Codex, Git, and AI-assisted development. Explain decisions and Git operations in plain language.

The owner spends time breaking complex SQL scripts into pieces to find where rows disappear, duplicate, or affect metrics. The proposed workbench has two user-selectable modes. **Static SQL X-Ray** flags potential problems from SQL alone. **Data-Backed SQL Debugger** would identify required source tables and use supplied extracts to investigate the effect of supported operations. Databricks SQL is the primary target. See [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md) for the initial vision and open questions.

## Competition and deliverables

- Workshop: 6 December 2026. Duration: one month. Internal target completion: 3 January 2027.
- Official stages in order: Understand, Plan, Build, Test, Review, Document, Ship, Automate.
- Judging: Lifecycle Coverage and Depth (30), Codex Capability Use and Fit (25), Model and Reasoning-Effort Discipline (20), Working Result and Engineering Craft (15), and Problem Worth Solving and Originality (10).
- Submission requires a public GitHub repository with genuine commit history, `AGENTS.md`, tests, a Codex Evidence Pack, and a live application URL or runnable release.

## Current position and next actions

Earlier environment and Git setup are owner-reported. T005 completed and verified the local documentation and evidence foundation. T006 is approved and in progress. Record repository commit and push results only after verifying them. All official stages are pending, and technical requirements and architecture are not yet finalized. Technology choices, security design, and implementation scope are also open.

Read [AGENTS.md](AGENTS.md), [PROJECT_STATE.md](PROJECT_STATE.md), and [TASKS.md](TASKS.md) before acting. The owner approved T006, the initial foundation commit and push. After T006, the next authorized task is Understand (T007). Plan is T008 and T009 depends on an approved plan.

## Evidence policy

Use the three evidence levels in [EVIDENCE_PACK.md](EVIDENCE_PACK.md). Prefer commits, pull requests, test results, workflow records, and original session evidence. Mark earlier setup as owner-reported and keep recommended model settings separate from confirmed actual settings. Preserve selected screenshots when useful. Exclude confidential SQL, datasets, credentials, and machine-specific paths.
