# Public shipping security review

## Baseline and scope

`git fetch origin main` succeeded on clean local `main`. HEAD, FETCH_HEAD and origin/main all resolved to `4053e56588e409527ebe58b6883dd67bd0dad6bb`. GitHub reported both PRs merged into main on 17 December 2026. PR 1 merged at 21:11:06 UTC as `519aa1f` and PR 2 at 21:18:53 UTC as `4053e56`. Git confirmed PR 1's merge commit is an ancestor of HEAD. [Landing and Example Library](https://github.com/Shashwat1703/TraceSQL/pull/1) · [Private feedback](https://github.com/Shashwat1703/TraceSQL/pull/2)

The owner selected Bubblewrap with a dedicated read-only runtime and kernel limits. The implementation uses the existing static engine and report format. The public web process reads registered debugger reports and exported synthetic preview metadata. Live diagnostic and upload handlers are registered only in trusted-local mode. Feedback remains with the web process. [Runtime contract and deployment prerequisites](../docs/guides/public-shipping.md)

## Local verification

- `python -m pytest -q tests/production tests/feasibility` passed all 604 regressions.
- The initial targeted HTTP, debugger and feedback regression run passed 33 tests with four browser cases deselected. The initial shipping suite passed 15 tests and failed its fixture comparison because Python tuples serialize as JSON arrays. The comparison now uses the published JSON representation and checks every preview field.
- The first combined frontend run had 70 passes and 62 browser setup errors during sandboxed Edge launch. A subsequent headless Edge run exposed a Windows TCP reset on an unconsumed POST to an absent route and a test event-loop conflict with session-scoped Playwright. The public 404 handler now consumes a time- and size-bounded body. Async test clients use their own thread. The focused rerun covering those changes passed 19 cases. Three target-host tests were skipped on Windows.
- Real local child processes exercised timeout, crash, excessive output, successful recovery and reaping. HTTP tests include oversized declared and streamed input, slow uploads, disconnect, origin checks, no-queue concurrency, rate rejection despite a forwarded-IP header, strict fields and startup failure. The HTTP policy tests substitute the Linux worker at its dispatch boundary.
- The full Edge frontend rerun passed all 134 tests in 74.61 seconds. A fresh public-demo process loaded without importing the static engine, debugger API or DuckDB.
- A clean wheel contained all four stored preview files byte-for-byte, all four new public modules and the public-web installation extra. Two packaging attempts encountered missing output paths under the long Windows sandbox temporary directory. Using a short temporary build directory succeeded with the same package inputs.

## Release status

The review checkout is Windows. WSL is uninstalled and no Docker or Podman executable was available. Linux namespace teardown, seccomp, runtime assembly, actual deployed cgroup/ingress enforcement and hosted capacity remain unverified. Three explicit Linux tests cover kernel denials and limits, supervisor death, and the real public HTTP-to-worker path. Require those results, host measurements and owner review before shipping. Kernel and supply-chain exposure, trusted ingress configuration and per-instance quotas are residual risks. [Host verification and fallback](../docs/guides/public-shipping.md#verify-before-authorizing-public-traffic)
