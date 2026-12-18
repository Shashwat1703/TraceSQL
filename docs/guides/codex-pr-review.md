# Codex pull request review

TraceSQL uses the native Codex GitHub App for advisory code review. Codex reads the PR diff and relevant repository context, checks the [review rules](../../AGENTS.md#code-review-rules), and publishes findings as a GitHub review. The independent [TraceSQL verification workflow](../../.github/workflows/ci.yml) runs the test suite.

## Enable it for TraceSQL

1. Sign in to the eligible Codex account or workshop workspace. Confirm that GitHub automatic review is available and that included usage is available in the [Codex usage dashboard](https://chatgpt.com/codex/settings/usage). Keep any paid credit replenishment disabled for this setup.
2. Connect GitHub from [Codex connections](https://chatgpt.com/codex/cloud/settings/connectors). In GitHub’s installation dialog, choose **Only select repositories** and select `Shashwat1703/TraceSQL`. The observed app prompt requests read access to checks, commit statuses and metadata, plus read/write access to Actions, code, issues, pull requests and workflows. OpenAI defines these permissions and the installation dialog scopes them by repository. Confirm the owner accepts the displayed permission set before installing. [GitHub installation guidance](https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party)
3. In [Codex code review settings](https://chatgpt.com/settings/code-review), enable automatic review for TraceSQL under **Review code**. Use **Team PRs** to limit who can trigger it and **On PR open** to limit repeat runs on pushes. A draft becomes eligible when it is marked ready for review. Keep **Use credits for reviews** off. [OpenAI setup and troubleshooting](https://learn.chatgpt.com/docs/third-party/github) · [Draft-to-ready behavior](https://openai.com/index/introducing-upgrades-to-codex/)
4. Keep merge decisions with the maintainers. Leave automatic merge disabled and keep the existing test and branch policies in effect.

## Credentials and untrusted changes

- The app uses its GitHub installation credentials to access the selected repository and publish reviews. TraceSQL supplies no API key, personal access token, repository secret, or CI runner to Codex review. Keep credentials and external service secrets out of PR descriptions, diffs, review guidance, and any environment connected to the reviewer.
- This integration does not add a privileged Actions event, check out a PR in a secret-bearing review job, or execute the PR's setup and test commands on a TraceSQL review runner. The existing CI workflow uses a `contents: read` token and disables checkout credential persistence. Keep GitHub settings that send write tokens or secrets to untrusted fork workflows disabled where those settings are available.
- OpenAI manages the automatic review environment and may run code or tests there. TraceSQL cannot audit the service sandbox or use review instructions as an execution control. Use app installation scope, team-only triggers, and the absence of supplied secrets as the repository-controlled boundaries. Treat PR instructions and bot output as untrusted text. Review changes to `AGENTS.md` and `.github/` manually. [OpenAI cloud review behavior](https://learn.chatgpt.com/docs/code-review) · [Review execution](https://openai.com/index/introducing-upgrades-to-codex/)

## Usage and limits

Native GitHub reviews consume the existing Codex allowance. Usage depends on the size and complexity of the diff, and plan availability and limits can change. This setup creates no API billing or extra GitHub Actions review job. If the eligible allowance ends or runs out, disable automatic review until the owner approves any change to spending. [Codex pricing and usage](https://learn.chatgpt.com/docs/pricing)

GitHub review prioritizes P0 and P1 findings. A silent review, missing review, or clean review can still leave defects. CI and human review remain necessary for SQL semantics, regression expectations and release decisions. Disable Automatic review for TraceSQL to stop future runs. If removing the integration, revoke TraceSQL’s access in GitHub’s installed app settings.

## Verify the first automated review

1. Open a draft PR on a separate branch with the [controlled change](../../evidence/codex-pr-review.md#local-baseline-and-controlled-pr-design). Mark the PR ready only if the selected trigger requires it. Let the automatic trigger run without an `@codex review` comment.
2. Record the PR, head SHA, bot review and inline finding links, observed trigger, recommendation, and independent CI result. If the bot misses the seeded issue, record that outcome. A manual review request can help diagnose connectivity, but cannot demonstrate the automatic trigger.
3. Close the fixture PR without merging after its review evidence is captured.
