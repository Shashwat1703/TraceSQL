# TraceSQL SQL pull request check

Open the PR's **Checks** tab, select **TraceSQL SQL PR check**, and open the workflow run summary. The summary lists each changed SQL file's analysis status, actionable findings with rule IDs and locations when available, and coverage gaps. The check uses the same Databricks static analyzer as the CLI. It analyzes whole changed files in the proposed merge, so a finding can point to a line outside the diff. [Static analyzer capabilities](static-xray.md)

## What runs

The workflow uses the PR merge commit and compares it with its first parent. It reads committed Git blobs for added and modified `.sql` files, ignoring extension case. A rename is treated as a deletion and an addition. Deleted files have no SQL to analyze. Nonregular files, invalid UTF-8 and over-limit inputs are reported as coverage gaps. Each run considers up to 20 SQL entries, 32 KiB per file and a 256 KiB Git change list. The existing analyzer enforces its own token, nesting and report limits. The job has a five-minute timeout and limits finding and gap details in the summary.

The runner extracts the checker, analyzer and pinned parser dependency declaration from the base commit. It reads PR SQL as data and runs no SQL, PR setup commands or PR application code. The PR workflow uses a `contents: read` token, with checkout credentials removed, and publishes to the Actions summary without a PR write token. Keep secret and write-token forwarding to fork workflows disabled and review workflow changes before merging. The first PR that introduces the checker can report bootstrap coverage unavailable because its base lacks the checker. A validation PR based on that setup branch can exercise it before merge. [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)

## Advisory and opt-in policy

The default returns success for findings and coverage gaps. A completed result with zero findings means the supported checks completed. Incomplete, unsupported and rejected results identify coverage limits. Static analysis does not verify catalog state, row impact, or database execution.

Maintainers can opt in using GitHub repository Actions variables.

| Variable | Effect |
| --- | --- |
| `TRACESQL_PR_REQUIRE_COMPLETE=true` | Fail when changed SQL has incomplete, rejected, unsupported or skipped coverage. |
| `TRACESQL_PR_BLOCK_RULES=select_star,null_comparison` | Fail when any listed rule is reported. Separate rule IDs with commas or whitespace. |

Policy failures and tool failures have separate messages and exit codes. The advisory check uses the existing GitHub-hosted runner allowance and the pinned open-source parser. It needs no paid API, model, or runtime service. The existing TraceSQL verification workflow still runs independently.
