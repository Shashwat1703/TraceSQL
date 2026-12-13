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
| T012-A | Shared frontend foundation | Implemented. Owner approved five screenshots. Local Edge passed all 14 frontend tests. Checkpoint pushed for required GitHub Actions verification. [Level 2 evidence](evidence/t012-a-frontend.md). |
