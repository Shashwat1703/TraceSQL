# TraceSQL tasks

T001 through T004-B are owner-reported. The foundation has been pushed. T007 Understand is complete with owner approval.

| Task | Description | Status |
| --- | --- | --- |
| T001 | Environment inspection | Complete |
| T002 | Prerequisites verification | Complete |
| T003 | Prerequisites installation and verification | Complete |
| T003-A | GitHub CLI troubleshooting | Complete |
| T004 | GitHub repository connection attempt | Complete. Restricted network access blocked the initial checks. |
| T004-A | Connectivity troubleshooting | Complete. Authentication and remote access were verified. |
| T004-B | Git initialization | Complete. No commits or pushes were made. |
| T005 | Minimal Project Foundation | Complete, verified locally. |
| T006 | Initial foundation commit and push | Complete, pushed as `1da1267`. |
| T007 | Official Understand lifecycle stage | Complete, owner-approved in T007-D. |
| T007-A | Independent problem investigation | Reviewed by owner. |
| T007-B | Owner clarification and requirements expansion | Accepted with T007-A as the discovery foundation. |
| T007-C | Final requirements consolidation | Complete, accepted in T007-D. |
| T007-D | Understand approval and Git checkpoint | Complete. Commit `2cec2c6` verified locally. Push reported by owner and consistent with local tracking ref. |
| T008 | Official Plan lifecycle stage | Complete with T009-E owner approval. |
| T008-A | Independent technical and architecture evaluation | Reviewed by owner. General direction provisionally accepted with revisions. |
| T008-B | Architecture challenge and provisional implementation plan | Provisional stack, P0–P2 priorities and refined feasibility gates documented. |
| T009 | Technical feasibility prototype | Plan feasibility complete. Experiment 3 deferred. |
| T009-A | Static parsing and dependency discovery | Owner-approved bounded pass. 24 tests passed. Build candidates recorded in project state. |
| T009-B | Generic baseline preservation and contribution reconciliation | Owner-approved bounded pass. 33 native tests passed. Build candidates recorded in project state. |
| T009-C | Typed file and population validation (experiment 4) | Bounded pass for explicit-schema CSV and same-engine Parquet. Owner approved. 40 typed tests and 97 combined passed. CSV is primary and Parquet is conditional. Exact-schema Parquet validation continues conditionally in Build. |
| T009-D | Plan-stage containment and deployment feasibility (experiment 5) | Local Profile B feasibility with 23 focused and 120 combined tests passed. Owner approved the local Profile B evidence. Host gates and Profile A isolation remain open. |
| T009-E | Final architecture approval and Plan closure | Owner approved. Plan complete. [Closeout checks](evidence/t009-e-plan-closure.md). |
| T010-A | Production foundation and static vertical slice | Owner-approved and pushed. Remote CI passed after a checkout-only fix. [Checkpoint evidence](evidence/t010-b-native.md#t010-a-checkpoint). |
| T010-B | Bounded native baseline and checkpoint adapter | Owner-approved and pushed. Remote CI and CLI smoke passed. [Checkpoint evidence](evidence/t010-c-csv.md#t010-b-checkpoint). |
| T010-C | Typed CSV adapter for the native snapshot | Owner-approved and pushed as `9a447d6`. Local regression and remote CI passed. [Checkpoint evidence](evidence/t010-d-planner.md#t010-c-checkpoint). |
| T010-D | Deterministic planner feasibility for CTEs, multiple JOINs and declared grain | Owner-approved and pushed as `0283fde`. Local regression and remote CI passed. [Checkpoint evidence](evidence/t010-e-generalized.md#t010-d-checkpoint). |
| T010-E | Production generalized diagnostics for typed snapshots and CSV | Implementation, review and remediation complete for the trusted-local profile. [Closure evidence](evidence/t010-e-f-remediation.md#t010-e-c-checkpoint-closure). |
| T010-E-F | Targeted corrections from independent generalized engine review | R-01 through R-05 confirmed by independent retest. |
| T010-E-C | Final snapshot provenance correction and checkpoint | R-06 corrected and 340 local regressions passed. [Closure evidence](evidence/t010-e-f-remediation.md#t010-e-c-checkpoint-closure). |
| T011 | Advanced production Static SQL X-Ray | Complete. T011-R2 independently approved after T011-F. 431 verified regressions. Checkpoint closure evidence recorded. [Level 3 evidence](evidence/t011-static-xray.md). |
| T011-F | Targeted correction of S-01 through S-04 | Locally verified, 431 regressions passed. Awaiting independent retest and owner approval. |
| T012-A | Shared frontend foundation | Owner approved. Pushed at `84cfb5a` and [CI passed](https://github.com/Shashwat1703/TraceSQL/actions/runs/49154494513). [Level 2 evidence](evidence/t012-a-frontend.md). |
| T012-B | Functional Static SQL X-Ray workbench | Implemented and locally verified. Awaiting owner review. [Level 3 evidence](evidence/t012-b-static-workbench.md). |
| T012-B-P | SQL Static Analysis usability refinements | Owner feedback incorporated for review. [Usability evidence](evidence/t012-b-p-usability.md). UX-012 and UX-013 were carried forward to T016-A. |
| T012-B-F | SQL Static Analysis owner acceptance corrections | Owner reported general acceptance after a cache bypass. P-25 through P-29 carry forward to T012-B-S-UI. [Acceptance evidence](evidence/t012-b-f-owner-acceptance.md). |
| T012-B-S | Cross-engine SQL structural correctness and syntax diagnostics | Locally implemented. Independent review requires changes before approval. [Level 3 evidence](evidence/t012-b-s-cross-engine-correctness.md). |
| P-21A through P-21C | Malformed SQL accepted by the static analyzer | Independently verified for the three original inputs. Related findings are tracked in T012-B-S-R. [Reproduction and regression evidence](evidence/t012-b-s-cross-engine-correctness.md). |
| T012-B-S-R | Independent cross-engine SQL correctness review | Changes required. P-21A, P-21B and P-21C independently verified for the originally reported inputs. Two High and three Medium findings remain. [Independent review evidence](evidence/t012-b-s-r-independent-review.md). |
| T012-B-S-F | Remediate independent findings R-01 through R-05 | All five corrected locally, pending independent verification. [Remediation evidence](evidence/t012-b-s-f-review-remediation.md). |
| T012-B-S-R2 | Focused independent remediation review | Changes were required at review. All nine original failure cases passed. The later owner decision authorizes proceeding with the frontend and defers further syntax remediation. [Independent re-review evidence](evidence/t012-b-s-r2-remediation-review.md). |
| T012-B-S-F2 | R2-01 explicit relation alias name, R2-02 JOIN USING identifiers, R2-03 trailing grouping/ordering separators | Corrected locally, pending focused independent verification. [Remediation evidence](evidence/t012-b-s-f2-final-remediation.m). |
| T012-B-S-R3 | Focused independent F2 review | Changes required. All six original R2 inputs are corrected. A DuckDB alias still reaches statement extraction, and two Medium findings remain. [Independent review evidence](evidence/t012-b-s-r3-f2-review.md). |
| T012-B-S-F3 | Remediate R3-01 through R3-03 | Independently verified within the existing scope. All 22 focused cases passed in [T015-R](evidence/t015-r.md#sql-and-workbench-coverage). |
| T012-B-S-UI | Static SQL editor syntax diagnostics and P-25 through P-29 | Implemented locally for owner review. Further syntax remediation is deferred by the owner. [Frontend evidence and captures](evidence/t012-b-s-ui.md). |
| T012-B-C | Development checkpoint | Owner acceptance and broader syntax remediation deferred. F3 retest completed in T015-R. [Checkpoint record](evidence/t012-b-checkpoint.md). |
| T013-A | Data Debugger frontend foundation | Development checkpoint. Owner acceptance deferred. [Verification and screenshots](evidence/t013-a-debugger-frontend.md). |
| T013-B | Data Debugger result visualizations | Development checkpoint. Owner acceptance deferred. [Result evidence and screenshots](evidence/t013-b-debugger-results.md). |
| T013-C | Data Debugger development checkpoint | Authorized checkpoint with deferred owner acceptance. [Checkpoint record](evidence/t013-checkpoint.md). |
| T014-A | Landing page and Example Library | Merged into main in [PR 1](https://github.com/Shashwat1703/TraceSQL/pull/1). [Lifecycle evidence and captures](evidence/t014-a-landing.md). |
| T014-B | Shared feedback modal, private storage and owner export | Merged into main in [PR 2](https://github.com/Shashwat1703/TraceSQL/pull/2). Hosting review pending. [Verification and screenshots](evidence/t014-b-feedback.md). |
| T015-A | Isolate public static analysis, bound admission and keep the public debugger fixture-only | Development checkpoint approved with T015-F. Linux acceptance remains a release gate. [Implementation evidence](evidence/public-shipping.md). |
| T015-R | Independent security review and automated integration-readiness assessment | Assessment complete. Public live security and deployment on hold. Integration conditional after two full frontend runs reproduced a local transport failure. [Findings and verdicts](evidence/t015-r.md). |
| T015-F | Remediate the public shipping review | Development checkpoint approved by the owner after the [focused retest](evidence/t015-f-retest.md). Linux acceptance and public release remain on hold. [Verification](evidence/t015-f.md). |
| T016-A | Beginner workbench guide and guided synthetic investigations | Implemented and locally verified for review. [Guide evidence](evidence/t016-a-user-guide.md). |
| Codex PR review | Advisory automated GitHub PR review | Native integration enabled for team PRs. CI and a manual finding verified the controlled regression. Automatic review delivery remains unverified. [Evidence](evidence/codex-pr-review.md). |
| Deterministic SQL PR check | Bounded static analysis of changed SQL files in GitHub Actions | Advisory workflow and published results verified on synthetic PR #6. Opt-in policies verified locally. Proposed in PR #3. [Evidence](evidence/sql-pr-check.md). |
