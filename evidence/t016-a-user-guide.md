# T016-A · Workbench user guide

## Understand and plan

The Documentation route previously summarized the two workbenches and linked to the report contracts. T016-A closes the beginner guide and guided investigations work identified as UX-012 and UX-013. The guide uses the existing Documentation route and shared styles. Example links use the registered synthetic cases. The public demo omits the local live Parcel scorecard link and includes a stored static exercise.

## Build and review

The guide explains structural facts, conditional risks, schema-, data- and business-dependent findings, data observations and report coverage. Graph instructions cover CTEs, inputs, the companion table and verified source jumps. Local setup explains CSV mapping, declared types, NULL markers, population, source business keys and output grain. The results section explains logical checkpoints, match bins, filters, groups, comparator totals and missing evidence.

The exercises use the stored template report, the local Parcel scorecard, Invisible JOIN error and Enterprise CTE investigation. The native report records 35,000.00 for the supplied comparator and 25,000.00 observed. T001 adds 10,000.00 and T002 removes 20,000.00. The resulting signed change is −10,000.00. The enterprise fixture declares quarter, entity and product as its output grain. The guide links the existing contracts for syntax, profiles and limits.

Public live analysis remains on hold. No engine, endpoint, report schema or deployment change was made.

## Test

Edge 159.0.4402.55 exercised the Documentation link, keyboard section jumps, internal anchors, example routes, public stored report readiness and viewport width at 1920×900, 1366×900, 1440×900 and 390×900. The two external contract targets were checked against the repository files. The first run yielded 4 passes and 3 failures because an existing global text locator matched both the guide copy and the header's Local mode label. Scoping the locator to the header restored the existing shell assertion. The focused browser rerun passed 7 tests with 6 deselected in 9.95 seconds.

- [Local guide at 1366×900](t016-a/user-guide-local-1366.png)
- [Public guide at 390×900](t016-a/user-guide-public-demo-390.png)

A separate focused run of live and stored fixture links, canonical debugger result views, the public results view and fresh-wheel byte comparison passed 9 tests with 19 deselected in 29.25 seconds. The wheel check included the updated Documentation template and stylesheet. `git diff --check` passed.

## Checkpoint disposition

T016-A is implemented locally for owner review. Git authorization in this session applied to T015. The public release hold and the [Linux acceptance checklist](../docs/guides/public-shipping.md#linux-operator-checklist) remain in force.

## T015 checkpoint and CI

The owner-approved development checkpoint `9f1bf00e0e869bd20383b8adb1a1c5e9a341f676` was pushed to main. GitHub Actions reported success for the Windows verify job in 3 minutes 53 seconds. This covers the checkpoint build, HTTP and browser tests, fresh wheel inventory, production and feasibility tests, and CLI smoke. The public release HOLD and Linux acceptance requirements remain in force. [CI run](https://github.com/Shashwat1703/TraceSQL/actions/runs/50293171743)

[Consolidated owner acceptance checklist](../docs/guides/owner-acceptance.md) covers the guide, both workbenches, landing, examples, feedback and pending Linux release gates.
