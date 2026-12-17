# T014-A landing page and Example Library

18 December 2026 · Build · Development checkpoint for owner review

## Understand and plan

The owner authorized T014-A at `2a0aa9f` in the dedicated `codex/t014-a-landing` worktree branch, alongside T014-B. The audit compared the landing and library with the [T012 Static Analysis checkpoint](t012-b-checkpoint.md), the [T013 Data Debugger checkpoint](t013-checkpoint.md), current workspace routes and the packaged synthetic evidence.

The landing showed a fixture illustration, the library omitted the two runnable Static Analysis examples, and three Data Debugger cards used the same JOIN description. The two workspaces already had functioning example loaders. The task reused those loaders and kept the approved hero, typography, palette and card treatments. It uses mode-aware links and captures from real workspaces.

## Build

- Local mode lists two Databricks SQL exercises, three stored static reports and four DuckDB Data Debugger investigations. The live static links preload SQL and leave the analysis action to the user. The debugger links preload the registered SQL, typed CSV files and profile settings. Users validate before running.
- Public demo lists three stored static reports and four stored Data Debugger investigations. The public debugger exposes synthetic dataset previews and supports exporting the stored report. Live analysis, uploads and execution require the trusted loopback app.
- The landing explains bounded Databricks checks, DuckDB Native comparator, CSV-native and Generalized profiles, and deterministic reports tied to inputs, settings and engine versions. The library gives each example a problem description and a learning objective.
- The mobile navigation wraps on the landing and library, and library SQL excerpts wrap within their cards. The task uses a page stylesheet for these changes.

## Test and review

The [UI verification skill](../.agents/skills/ui-verification/SKILL.md) was applied with installed Edge **159.0.4402.55** and isolated Playwright contexts. The local server bound to `127.0.0.1:8001`; the public demo server used a separate ephemeral loopback port. Checks covered desktop viewports at 1920×1080, 1440×900 and 1366×768, and narrow viewports at 390×844 and 320×700.

Browser checks exercised the current-mode links, keyboard skip link and section jumps, visible focus, activation, navigation bounds, image decoding, console errors and unexpected requests. All three static cards matched their saved report JSON in both modes. The two live SQL exercises matched their source text, and analysis produced the expected JOIN finding and the existing parcel report fingerprint. All four local debugger examples validated and reproduced their canonical report bytes. All four public debugger examples loaded the SQL and dataset previews and exported the canonical stored report bytes. The browser verified the existing GitHub link's destination against the configured repository URL. Remote reachability could not be verified from the available web surface.

The default sandbox prevented Edge from starting. The browser tests used approved escalation. The pip wheel wrapper failed inside its temporary cache path. A direct build with the configured setuptools backend succeeded and the wheel contained all three product captures and the library metadata.

- With `TRACESQL_TEST_BROWSER=msedge` and `TRACESQL_TEST_LOCAL_PORT=8001`, `python -m pytest -q -s --tb=short tests/frontend/test_landing_library.py` passed **22 tests in 123.41 s** on the final pages.
- The first full frontend run caught a duplicate mode label in the landing copy. After the copy was corrected, all three navigation regressions passed. The full final `python -m pytest -q -s tests/frontend` run reported **85 passed and 2 failed in 279.62 s**. The public debugger API check hit a Windows connection abort, and the native workspace example picker did not reset in time. Both passed on an isolated port 8001 rerun with `-k 'rejects_untrusted_origins_public_input_and_paths or real_investigation_and_evidence'` against the debugger API and browser suites. The rerun passed **4 tests in 13.69 s**, including the CSV-native picker case that had failed in the earlier full run.
- `python -m pytest -q tests/production tests/feasibility` passed **604 tests in 144.93 s**. `python -m pip check` passed. All nine evidence images matched their recorded viewport sizes, and their relative links resolved.
- `git diff --check` passed. The shared base template and stylesheet, API implementations and original example fixtures matched the checkpoint.

## Captures

The landing was visually compared with the [approved baseline capture](t012-a/landing-1920x1080.png).

| View | Capture |
| --- | --- |
| Local landing | [1920×1080](t014-a/local-landing-1920x1080.png) · [1366×768](t014-a/local-landing-1366x768.png) · [390×844](t014-a/local-landing-390x844.png) |
| Local landing profiles and debugger panel | [1366×768, scrolled](t014-a/local-landing-scope-1366x768.png) |
| Public landing | [1440×900](t014-a/public-demo-landing-1440x900.png) |
| Local examples and debugger cards | [1440×900](t014-a/local-library-1440x900.png) · [1440×900, scrolled](t014-a/local-library-debugger-1440x900.png) |
| Public examples | [1366×768](t014-a/public-demo-library-1366x768.png) · [390×844](t014-a/public-demo-library-390x844.png) |
| Product images | [Sales by territory](../src/tracesql/web/static/previews/static-analysis.png) · [Projection star](../src/tracesql/web/static/previews/static-report.png) · [Invisible JOIN error](../src/tracesql/web/static/previews/data-debugger.png) |

## Document, ship and automate

The task board links this record. The authorized ship scope is a local commit to `codex/t014-a-landing` for owner review. The existing frontend suite discovers the new Playwright tests. Its default ephemeral-port behavior is preserved for CI, and `TRACESQL_TEST_LOCAL_PORT=8001` reproduces the task's local-port check.
