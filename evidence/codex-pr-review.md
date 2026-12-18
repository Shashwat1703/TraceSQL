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

For the live trial, open a draft PR with that one-line regression on a separate branch and mark it as a validation fixture to be closed without merging. After confirming automatic review is active for the test PR, capture the PR URL, head SHA, trigger, bot review URL and the finding's location, impact and requested correction. Check the existing CI result independently. Record any missing or incorrect bot finding as an observed limitation. No GitHub PR, bot review or Actions run has been produced for this trial yet.
