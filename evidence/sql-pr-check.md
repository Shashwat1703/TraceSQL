# Deterministic SQL PR check evidence

Native Codex automated review is configured with team-only review and repository-scoped app access. Automated delivery remains unverified. This record covers the independent deterministic GitHub Actions check. [Native review trial](codex-pr-review.md) · [Deterministic check guide](../docs/guides/sql-pr-check.md)

## Local verification

With Python 3.13.17, `python -m pytest -q tests/production tests/feasibility` returned **607 passed in 127.66s**. The first focused run exposed a Windows output encoding mismatch. The checker now writes UTF-8 explicitly, and the regression suite passed after the correction. After the hosted package-install change, `python -m pytest -q tests/production/test_sql_pr_check.py` returned **3 passed in 19.22s**.

The synthetic files were labeled before examining output. The matched NULL tests distinguish ordinary equality from an explicit missing-value test. The opaque template file places a supported projection in an independent second statement.

| File | Expected and observed locally |
| --- | --- |
| `clean.sql` | Completed with zero findings for `IS NULL`. |
| `risk.sql` | Completed with `null_comparison` on line 3. Equality with literal NULL yields UNKNOWN. Use `IS NULL` if testing for missing values. |
| `partial.sql` | Incomplete due to `relation_template` and unresolved source-column coverage. The independently supported `select_star` on line 2 remained visible. |

`python -I tools/sql_pr_check.py 7c01d1a 22ba005` returned exit 0. Repeating it with `TRACESQL_PR_REQUIRE_COMPLETE=true` or `TRACESQL_PR_BLOCK_RULES=select_star` returned exit 1, with a distinct policy message for each. The tests also exercised Git-object reads despite working-tree edits, deletion, a symlink entry, the byte and file budgets, invalid UTF-8, output determinism and a Git failure.

## Hosted verification

[Controlled draft PR #6](https://github.com/Shashwat1703/TraceSQL/pull/6) targets the setup branch so the checker is present in the trusted base. GitHub showed only the three SQL files changed at initial head `22ba005434228bde234e0b93ccc519b8b1652a06`.

The [first Actions run](https://github.com/Shashwat1703/TraceSQL/actions/runs/50378422564) was cancelled by PR concurrency when the fixture head advanced. Its checkout log showed a blob-filtered fetch. The workflow removed the sparse checkout configuration so the private repository's SQL blobs and analyzer files are available after checkout removes its credentials. The new fixture head `a5839f77ac7ab81c26545625418cd217eb104712` kept the same SQL diff. GitHub queued the [SQL check rerun](https://github.com/Shashwat1703/TraceSQL/actions/runs/50378917778) and [existing verification rerun](https://github.com/Shashwat1703/TraceSQL/actions/runs/50378917933).

The SQL check rerun completed checkout and Python setup but failed because the analyzer's version lookup requires installed TraceSQL package metadata. The workflow now installs the package from the trusted base archive, including only its default dependency set. The next [SQL check](https://github.com/Shashwat1703/TraceSQL/actions/runs/50379144181) and [existing verification run](https://github.com/Shashwat1703/TraceSQL/actions/runs/50379144324) used the unchanged SQL fixture at head `5dc09452fdc627a54f7c9a2b3e76a5691a849fad`.

The SQL check succeeded in **23 seconds**. GitHub's published run summary confirmed all three rows and both findings from the local expectation table, including the `relation_template` and `unresolved_source_column` gaps and the advisory outcome. The job log showed effective `Contents: read` and `Metadata: read` permissions and installation of TraceSQL 0.1.0 and SQLGlot 30.40.0. The opt-in blocking policies were exercised locally with the same fixture. The hosted run used the default advisory policy.

Independent Windows CI's [first run](https://github.com/Shashwat1703/TraceSQL/actions/runs/50378422577) failed during checkout after three connection failures to GitHub. The [next run](https://github.com/Shashwat1703/TraceSQL/actions/runs/50378917933) succeeded on the identical SQL diff. No changes were made to the existing CI workflow.
