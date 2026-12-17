# T014 integration verification

## Understand and plan

Both task commits have the same direct parent, `2a0aa9f6887ed779fb62f9266730d740f30fbb57`, which matched GitHub `main` before either branch was pushed. The clean landing and feedback worktrees started at `36d5524` and `63b35ac` respectively. The starting checkout remained on the unchanged checkpoint for comparison. The two features retain separate review and CI gates.

- [T014-A lifecycle evidence](t014-a-landing.md) · [T014-A PR](https://github.com/Shashwat1703/TraceSQL/pull/1)
- [T014-B lifecycle evidence](t014-b-feedback.md) · [T014-B PR](https://github.com/Shashwat1703/TraceSQL/pull/2)

## Build and review

T014-A changes landing and library content, package data and the live static example loader. T014-B uses the shared header to provide the feedback dialog and adds bounded SQLite-backed submission and private CLI retrieval. The combined candidate automatically merged both sets of application route changes. The landing and library layout stylesheet continues to apply alongside the shared feedback stylesheet.

The explicit CI command and the end of the task table both conflicted. The resolutions retain both new browser suites and both task rows. The landing worktree received a CI-only commit, `c6a6dc2`, before the combined candidate was prepared in the feedback worktree. `git diff --cached --check` passed on the resolution.

## Test

A combined smoke check with Edge 159.0.4402.55 covered the five principal routes in local and public-demo mode at 1920×1080, 1440×900, 1366×768, 390×650 and 320×700. All 50 route, mode and viewport combinations passed. The check opened the dialog by keyboard, verified initial focus and focus restoration after Escape, and checked page width and uncaught page errors.

### Reported intermittent failures

- **Windows loopback HTTP abort.** Three isolated runs of `test_debugger_rejects_untrusted_origins_public_input_and_paths` at the untouched baseline produced one pass and two WinError 10053 failures while reading the HTTP status for a public-demo POST. A direct ASGI check at the baseline verified all four expected public-demo 404 and local cross-origin 403 responses without the HTTP server and loopback socket. The failure predates both branches and the evidence places it in the HTTP transport path. The exact transport trigger remains unidentified.
- **Data Debugger picker reset.** Reproduced a baseline browser race by delaying delivery of `debugger.js`. The picker already accepted a selection, but no example request was sent and the selection did not reset even after the module finished loading. A new selection after module initialization loaded the example and reset the picker. This is a pre-existing UI initialization defect, and the controlled reproduction supplies a plausible explanation for the reported timeout. The first combined run reproduced the timeout in the native variant. The integration fixes it by enabling the picker only after its handler is installed and adds a test that holds the module request. The test initially failed because Playwright could not wrap a built-in list method as a route handler. After changing the callback to a Python function, the delayed-module test passed on Edge.


The first combined run of `python -m pytest -q -s --tb=short tests/frontend tests/production tests/feasibility` ended with **718 passed and 1 failed in 217.91 s**. The failed test was the native debugger picker case. All 22 landing and example-navigation cases and all 28 feedback cases passed in that run. In separate targeted loopback checks against the combined candidate, all three runs reproduced WinError 10053. The same direct ASGI probe again returned the four expected 404 and four expected 403 responses.

The first rerun with the picker fix passed the three existing debugger variants but reported two failures overall while the initial test callback was still loaded. The final `python -m pytest -q --tb=short tests/frontend tests/production tests/feasibility` run with the corrected callback finished with **719 passed and 1 failed in 240.76 s**. All picker tests, both feature suites, and all production and feasibility regressions passed. The sole remaining failure was the baseline Windows loopback abort. No test was skipped or weakened.

## Document, ship and automate

The branch tips pushed as separate PRs. [T014-A CI with the Example Library suite](https://github.com/Shashwat1703/TraceSQL/actions/runs/50154718057) and [standalone T014-B CI](https://github.com/Shashwat1703/TraceSQL/actions/runs/50154663399) both passed. T014-B's standalone run does not cover the combined candidate or its picker fix.

GitHub reported PR #1 as `CLEAN` and `MERGEABLE`, the `verify` check as `SUCCESS`, and an empty review list and decision. The branch endpoint reported `protected: false`, with no enforced status checks. The detailed branch protection and both ruleset endpoints returned HTTP 403 with a plan or repository visibility restriction. Codex automatic approval review rejected the merge before execution because the attempted gate could pass without a completed review. GitHub did not reject a merge request.

For future solo-project merges, record an independent Codex review against the exact base and head SHAs. Attach the findings, disposition and test evidence to the PR. Require a successful CI run on the reviewed merge candidate and repeat review and verification for subsequent code changes. Have the owner explicitly authorize the exact reviewed head for merge once the applicable approval policy recognizes that evidence. A review record and CI result are procedural gates under the observed repository settings. This proposal makes no changes to settings and creates no GitHub approval.

T014-A still needs a completed eligible GitHub review for the current Codex merge gate. After T014-A lands, refresh the T014-B candidate against the resulting main, review its final diff and wait for passing CI before merging it. Owner acceptance remains pending.

## Update after PR #1

The owner merged PR #1 as `519aa1f`. The PR #2 branch now includes that main commit and retains the independently reviewed `5336f76` candidate in its ancestry. The merge completed without conflicts. The PR diff retains feedback, the debugger initialization fix and its regression test. The combined CI run for this updated head is recorded on PR #2.
