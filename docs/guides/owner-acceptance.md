# Owner acceptance checklist

Use the existing synthetic examples. Record the date, browser, outcome and any issue for each item. Prior T015 CI and T016-A browser evidence cover automated checks. Focus this session on the guide and unresolved behavior.

## Documentation and navigation

- [ ] Open Documentation from the header. Follow each section link using the keyboard and check readability at desktop and narrow widths.
- [ ] Follow the stored unresolved-template report. Confirm the NULL finding remains visible with incomplete coverage. In local mode open Parcel scorecard and follow its CTE dependencies.

## SQL Static Analysis

- [ ] Select Sales by territory locally. Analyze SQL, select the LEFT JOIN finding and inspect its assumptions and source location.
- [ ] Switch between graph and table, inspect coverage and export JSON. Edit SQL and confirm stale evidence is handled clearly.

## Data Debugger

- [ ] Load Invisible JOIN error locally. Inspect CSV mapping, types, NULL marker and business key. Validate and run.
- [ ] Inspect Business Keys and the comparator waterfall. Confirm 35,000.00 reference, 25,000.00 observed and −10,000.00 change.
- [ ] Load Enterprise CTE investigation. Inspect the declared grain, validate and run, then follow a JOIN and filter checkpoint and review coverage.
- [ ] Check that editing configuration invalidates readiness and previous results remain available through the history control.

## Landing and Example Library

- [ ] Follow both workbench links from Landing and open a stored report from Examples.
- [ ] Follow a local example link and confirm its configuration loads. In public demo, verify stored reports open and uploads and live runs remain unavailable.

## Feedback

- [ ] With private storage configured, open Share Feedback by keyboard, check validation and submit synthetic feedback. Confirm success and owner-only retrieval.
- [ ] Check the unavailable-storage message with storage unconfigured. Avoid real contact information.

## Public release remains on hold

- [ ] On the actual Linux host verify runtime image integrity, permissions, mounts, launcher provenance and cgroup limits. Run all three Linux acceptance tests.
- [ ] Verify timeout, process-tree cleanup, recovery, ingress limits, TLS, privacy and durable private feedback storage before any release decision.

Record owner acceptance and unresolved issues in the task evidence. Public live analysis remains disabled.
