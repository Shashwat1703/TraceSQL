# Codex pull request review

## Requirements and decision

The organizer’s public page confirms the month-long contest and included Codex usage for the build. It does not specify the Automate rubric, mandatory triggers, or whether a GitHub Actions workflow is required. The project handoff lists Automate as a lifecycle stage, and the roadmap calls for evidence from an actual PR check. The owner reports that the detailed participant rubric is unavailable and that mandatory use of GitHub Actions or Codex reviews is unconfirmed. [Organizer page](https://www.geeksforgeeks.org/build-with-codex) · [Project handoff](../HANDOFF.md) · [Roadmap](../docs/planning/implementation-plan.md)

The owner request calls for advisory PR findings on correctness, security, regression risk and repository conventions, with credential and execution isolation, operating guidance, and observed evidence from a controlled PR.

| Option | Benefits and constraints |
| --- | --- |
| Native Codex GitHub App | Reviews diffs and publishes GitHub reviews under an eligible Codex allowance. No repository API key or review runner is needed. Confirm what the app requests at installation, scope it to TraceSQL, and check existing entitlement and usage before enabling it. OpenAI documents P0 and P1 reporting for GitHub code review. The provider controls the review runner and app permission set. [Review guide](https://learn.chatgpt.com/docs/third-party/github) · [Pricing and usage](https://learn.chatgpt.com/docs/pricing) · [GitHub App permissions](https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party) |
| Custom GitHub Actions workflow | Repository-controlled trigger, review criteria and permission boundary. Use a trusted workflow and trusted policy, treat PR changes as bounded text, disable model command execution, and separate the read-only model job from advisory PR publication. Live use of the official Action requires metered API authentication and owner approval for the cost. [Official Action and security checklist](https://learn.chatgpt.com/docs/github-action) · [Command execution configuration](https://learn.chatgpt.com/docs/config-file/config-reference) |

The owner chose the native GitHub App with an existing eligible allowance and authorized commits, pushes and draft PRs. The [operator guide](../docs/guides/codex-pr-review.md) covers setup, repository access, secret handling, usage and rollback. GitHub reported `main` as the default branch, repository visibility as `private` and `allow_auto_merge: false`. No repository settings were changed. Existing verification is configured in [ci.yml](../.github/workflows/ci.yml). TraceSQL-specific [review rules](../AGENTS.md#code-review-rules) cover incomplete SQL analysis, debugger reconciliation and public execution boundaries. Codex web settings redirected to sign-in, so the installation, allowance and trigger are unverified.

## Local baseline and controlled PR design

With Python 3.13.17, `python -m pytest -q tests/production tests/feasibility` returned **604 passed in 45.86s**. The existing workflow file has no local diff.

A local check ran `tracesql.cli.main` against the existing synthetic `tests/production/fixtures/incomplete.sql`. The baseline returned exit `3` and status `incomplete`. Temporarily changing only `EXIT_CODES[Status.INCOMPLETE]` in memory returned exit `0` with the same status. Git-tracked application code and test expectations were untouched. The change would cause a caller relying on exit codes to treat partial analysis as success.

## Remote trial

- [Setup draft PR #3](https://github.com/Shashwat1703/TraceSQL/pull/3) proposes the review guidance and operator guide against `main`.
- [Controlled draft PR #4](https://github.com/Shashwat1703/TraceSQL/pull/4) targets the setup branch so the review rules are present in its base and the diff contains only the one-line change to `src/tracesql/cli.py`. GitHub confirmed head `feb984028e7a356f5f8ba200af1abeeaa8870ff7`, draft status and no submitted reviews at the first check. The PR is marked as a fixture to close without merging.
- Running `python -m pytest -q tests/production/test_cli.py` on the fixture returned **1 failed, 6 passed in 8.20s**. The [independent GitHub verification job](https://github.com/Shashwat1703/TraceSQL/actions/runs/50370556832/job/155396020876) failed in Run production tests with **1 failed, 437 passed in 29.01s**. Both runs identified `test_cli_status_and_exit_code[incomplete.sql-incomplete-3-1]` and exit `0` instead of `3`.
- The GitHub App installation initially showed **All repositories**. Changed the setting to **Only select repositories** and verified `Shashwat1703/TraceSQL` was the only selection. The [operator guide](../docs/guides/codex-pr-review.md#enable-it-for-tracesql) records the app's fixed permissions. GitHub also reported that the private repository has fork PR workflows, write-token forwarding, and secret forwarding disabled.
- Codex showed repository automatic review enabled with **Team PRs** and **On PR open**. **Use credits for reviews** was off. The signed-in usage dashboard showed remaining included allowance and zero credit balance. GitHub recorded PR #4's `ready_for_review` event at `2026-12-18T19:37:31Z`. After the first observation window showed no review, comment or review status, the trigger was temporarily changed to **On every push** and commit `7a49d430f4fa05d168fb222f0b03ed47c60321a6` was pushed without changing the fixture diff. No review was requested manually. The bot result is pending.
- The setup draft's [verification run at `174802e`](https://github.com/Shashwat1703/TraceSQL/actions/runs/50372777030) succeeded with the existing CI workflow.
