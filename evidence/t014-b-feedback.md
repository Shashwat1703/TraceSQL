# T014-B feedback checkpoint

18 December 2026 · Branch `codex/t014-b-feedback` · Base `2a0aa9f`

## Understand and Plan

The owner requested a feedback form on all principal pages, with no automatic openings, private persistent storage, owner-only retrieval and preservation of both workspaces. The task authorized a local checkpoint commit on its dedicated branch.

The shared header gives the button space in the layout. The browser’s native dialog supplies modal focus and an inert background. SQLite supplies durable local transactions without a separate database service. A shared database would support more than one instance at the cost of a separately configured service. The single-instance preview setup keeps feedback opt-in and leaves any public host decision to deployment review.

## Build

- All five principal pages use the shared form in local and public demo mode. Opening it requires user action. Escape, Close and Done return focus to the header button. Validation and recoverable errors leave the draft available.
- The API accepts a fixed set of fields and page identifiers, stamps its own version and UTC time, and provides only a write method. The browser request omits its referrer and credentials. It sends no workspace state. Feedback data and the SQLite journal stay in the configured private directory. Storage under the served assets directory is rejected.

## Test

- Applied the repository UI verification skill manually. Used Python 3.13.17 with the project’s preinstalled dependencies and this worktree on the import path. `python -m pip check` reported no broken requirements.
- With `TRACESQL_TEST_BROWSER=msedge` and `TRACESQL_FEEDBACK_TEST_PORT=8002`, `python -m pytest -q -s --tb=short tests/frontend/test_feedback.py` passed 28 tests on Edge 159.0.4402.55.
- The full `python -m pytest -q -s --tb=short tests/frontend` run passed 92 tests and failed one existing Data Debugger API test, `test_debugger_rejects_untrusted_origins_public_input_and_paths`. Windows aborted a loopback connection with WinError 10053 before the test received an HTTP response. Isolated reruns reproduced that error on the feature branch and on the `2a0aa9f` checkpoint. One baseline rerun also passed.
- `python -m pytest -q --tb=short tests/production tests/feasibility` passed all 604 tests.
- The initial sandboxed run passed 23 API and storage cases, then reported four browser setup errors because Edge closed during launch. An approved host run passed all 27 cases at that point. The 28-case rerun includes the served-assets storage check and the browser referrer assertion.
- Browser checks covered keyboard focus, Escape and button dismissal, arrow-key rating selection, required fields, loading, a simulated unavailable response with draft recovery, and acknowledgement from the real loopback endpoint. The test inspected the exact outgoing JSON and the persisted row, including the server-generated version and UTC timestamp. HTTP tests exercised the public demo write endpoint, rejected extra fields, an oversized chunked body and cross-origin requests, and observed rate limiting. A separate CLI process exported the retained data. Both workspace editors retained their synthetic SQL.
- The wheel build through pip failed to create its temporary output file under the Windows sandbox. Calling the configured setuptools build backend with a workspace output directory succeeded, and the resulting wheel contained both feedback modules, the template, CSS and JavaScript.

## Review

- Reviewed the JSON size and read time limits, same-origin checks, process-local abuse limits, transactional retention and record cap, and failure paths for missing or inaccessible storage. Deployment still requires a durable private volume, host permissions, proxy controls and scheduled pruning during idle periods.

## Screenshots

The captures use synthetic SQL and feedback. The email uses the reserved `.test` domain.

| Page | Viewport | Capture |
| --- | --- | --- |
| SQL Static Analysis | 1440×900 | [Form with validation guidance](screenshots/t014-b-feedback/feedback-form-1440x900.png) |
| SQL Static Analysis | 1440×900 | [Unavailable-storage state with draft intact](screenshots/t014-b-feedback/feedback-failure-1440x900.png) |
| SQL Static Analysis | 1440×900 | [Confirmed submission](screenshots/t014-b-feedback/feedback-success-1440x900.png) |
| Data Debugger | 1920×1080 | [Desktop modal](screenshots/t014-b-feedback/feedback-debugger-1920x1080.png) |
| Data Debugger | 1366×768 | [Compact desktop modal](screenshots/t014-b-feedback/feedback-debugger-1366x768.png) |
| Data Debugger | 390×650 | [Narrow viewport modal](screenshots/t014-b-feedback/feedback-debugger-390x650.png) |

## Document, Ship and Automate

- The [owner guide](../docs/guides/feedback.md) covers private filesystem access, durable storage, limits, retention and JSON Lines export.
- The [CI workflow](../.github/workflows/ci.yml) includes the feedback API and browser tests. The test module uses an ephemeral port by default and supports `TRACESQL_FEEDBACK_TEST_PORT=8002` for the targeted local run.
- Shipping scope is the local branch checkpoint. Owner acceptance and hosting review remain pending.
