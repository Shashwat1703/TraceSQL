# T011 advanced production Static SQL X-Ray

**Level 3 · Build · 13 December 2026.** Local implementation and verification complete. The initial `git status --short --branch` returned only `## main...origin/main`. Both `git rev-parse HEAD` and `git rev-parse origin/main` returned `a08b1c395e11a2fca9536f105fa1cc0fa7c5163a`. The owner reported successful remote CI for that checkpoint. The local baseline run of both suites passed 340 tests in 47.36 s.

## Audit and implementation decisions

T010-A already parsed flat Databricks scripts, discovered SQLGlot scopes, distinguished relations from CTEs, collected qualified/correlated references and propagated gaps across dependencies. It recognized a whole double-brace relation after FROM/JOIN and named scalar parameters. Dotted brace forms and dollar templates were opaque. Three detectors covered projection stars, right-side literal comparisons after LEFT JOIN and a single equality into plain SUM. Clause text was regenerated, without verified editor ranges. The CLI read entire files. The v1.0 report represented coverage by capability and had no per-rule outcome within each scope.

The T009-A oracle supplied independently labelled graph paths, partial-input and correlated-reference cases, the parcel script and a longer dependency chain. Its experiments with supplied catalogs and unique-key hints remain outside the production static interface. Physical column validation, Databricks session resolution and complete column lineage still need more evidence.

The implementation plan was to keep the existing scope traversal and serialization, label decisive test cases, add bounded template preparation and admission, extend diagnostics and navigation, then run the enterprise, compatibility and release checks. This follows the approved parser-only design. Decisions within T011 were as follows.

- A token-aware pass substitutes opaque relation names and unbound named parameters only in recognized contexts. It tracks original spans, collision-free parser names and length changes. An opaque qualified relation yields one unresolved edge. Global text substitution would also alter comments or quoted literals.
- Scope-local IDs, source aliases and directional edges remain stable. Correlation has an explicit edge and column-level owner. Duplicate or unknown derived projections yield gaps. No catalog lookup is necessary.
- Static v1.0 gained additive statement, scope, finding and fragment fields. The existing coarse coverage and CLI conventions remain usable. Separate static dataclasses avoid adding fields to native report payloads. The [workbench guide](../docs/guides/static-xray.md) defines the exact extension, rules and status codes.
- The source digest and editor ranges share the original normalized-input convention. A range must pass an original-token check anchored in parser metadata. The full normalized SQL stays with the caller. A bounded prefix or regenerated clause is explicitly labelled.
- The approved 32 KiB input, eight statements, 4,096 tokens, 32 levels and 256 KiB output remain the starting limits. Additional in-process ceilings are 4,096 AST nodes, AST depth 64, 128 scopes, 256 dependency edges, 128 findings and 512 characters per fragment. These are local implementation choices. Target-host capacity and whole-job enforcement remain future gates.

## Rule decisions and negative controls

| Family | Promoted checks | Decisive control or deferral |
| --- | --- | --- |
| Outer join | Supported comparisons, IS NOT NULL and conservative WHERE truth values on a NULL-extended side | Moving the test into ON, testing the preserved side, IS NULL and a NULL-preserving OR avoid the finding. Unknown predicates can be partial. |
| JOIN amplification | Direct INNER/LEFT equijoin keys, including conjunctions, linked to affected SUM inputs | DISTINCT/windowed SUM and a right input grouped by the join key suppress the measure finding. Adding another grouping dimension restores the possibility. |
| NULL comparison / NOT IN | Equality and inequality with literal NULL, explicit NULL list member, potentially nullable direct subquery output | Null-safe equality, IS NULL, a non-NULL literal list and a directly filtered non-NULL subquery key avoid the corresponding finding. |
| Division | Literal zero, variable numeric denominators and supported COALESCE interactions | Nonzero constants, NULLIF, searched CASE, try_divide and a safe COALESCE fallback. Complex denominator proofs remain partial. |
| Declared grain | Match simple bound GROUP BY columns to projected names, including aliases. Identify missing and additional declared dimensions. | Matched dimensions produce no advisory. Stars, unsupported grouping expressions and unavailable bindings limit assessment. No uniqueness claim. |
| Projection / statement boundaries | Qualified and bare source projection stars and statement-specific unsupported or incomplete results | COUNT(*) and an implicit star synthesized by the parser for VALUES do not constitute source projection stars. |
| Temporal | Conditional overlap for a single equality-key join with matching date/timestamp casts and an explicit half-open interval | Removing a bound or key, changing the point or switching to numeric casts suppresses the finding. Calendar policy and missing-validity inference are deferred. |
| Window | Potential ties in ordered ROW_NUMBER over a source | RANK, DENSE_RANK and a singleton source-free SELECT avoid the row-number advisory. No actual ties are inferred. |
| Set operations | Positional UNION/EXCEPT, ALL/DISTINCT, scope operands, explicit width mismatch and star uncertainty | Ordinary SELECT has no set observation. Type coercion and actual duplicate counts are deferred. |
| CASE / COALESCE / NULLIF | Affect division guard evaluation | No standalone function-presence warning. General expression interpretation remains outside the profile. |

## Demonstration and stress evidence

The [parcel scorecard](../examples/static/parcel_scorecard.sql) contains 232 lines and 6,278 normalized UTF-8 bytes. The production report was incomplete with nine catalog-unverified relation candidates. Its first statement had 15 CTEs, 20 scopes and 31 dependency edges. The second completed with one scope and one edge. The independent oracle checks the named CTEs and direct CTE dependencies, the correlation and set branches, the opaque policy input and exact finding set. [Enterprise oracle](../tests/production/test_static_enterprise.py)

| Scope | Expected and observed finding |
| --- | --- |
| scan_candidates | window_order_ties on ROW_NUMBER |
| inspected | outer_join_null_rejection on the site-check WHERE predicate |
| labelled_route_units | join_fanout with SUM(d.measured_units) |
| Independent yard SELECT | select_star, division_zero on the unguarded rate, null_comparison, not_in_null |

The NULLIF-protected rate, DENSE_RANK and untyped temporal condition produced no corresponding risk finding. The policy relation and period start remain unresolved. Six findings had verified ranges. The NOT IN fragment used scope navigation. Pretty JSON measured 92,734 bytes with SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`.

The 60-CTE synthetic chain completed with all 61 scopes, 61 dependency edges and a 103,328-byte report. Tests cross the real scope, edge, finding and depth ceilings and inject smaller AST, graph, finding and byte budgets to check rejection codes. The historical 235-line chain also ran through production, yielding 49 scopes in its first statement. Its unresolved input kept the script incomplete.

## Failures, corrections and verification

The SQL golden-verification skill was read and applied manually. Expectations came from synthetic SQL, local feasibility labels and documented dialect semantics. This was a local implementation and verification session. A separate T011 reviewer has not signed off. No model or reasoning settings were owner-confirmed.

- Before implementation, the first 38 paired controls produced 20 failures and 18 passes. The failures included missing NULL/division findings, compound-key SUM amplification, outer IS NOT NULL, grain options, template provenance, navigation and budgets. The complete original baseline had passed before those controls were added.
- Two prior exact expectations needed targeted changes. The historical enterprise fixture now also has a conditional ROW_NUMBER finding. Simple `${source}` is incomplete with an opaque input, while `${source + 1}` stays unsupported. Positive and negative coverage for both spellings is retained.
- A quoted-identifier navigation control initially returned null because the parser normalized case inside backticks. Token verification now preserves the original excerpt and supports earlier substitutions. A temporary syntax error in the template preparer stopped collection and was corrected before rerunning.
- Manual controls exposed a false source-star finding for a parser-generated VALUES projection, a tie advisory for source-free ROW_NUMBER and a missed Databricks TIMESTAMP cast. Targeted regressions cover the corrections. The timestamp parser node uses a time-zone-aware type for this spelling.
- The first wheel build failed at the Windows temporary wheel path. A fresh package-input copy and a short workspace temporary directory produced an offline wheel. The final wheel matched every production Python source file byte-for-byte.

| Final local verification | Observed result |
| --- | --- |
| `python -m pytest -q tests/production` | 242 passed in 37.96 s, exit 0. Includes native v1.1, CSV v1.2 and generalized v1.3 regressions. |
| `python -m pytest -q tests/feasibility` | 166 passed in 26.97 s, exit 0. Combined total 408. |
| `python -m pytest -q tests/production/test_static_xray.py tests/production/test_static_enterprise.py` | 68 passed in 4.06 s, exit 0. Included within the 242. |
| `python -m pytest -q tests/production/test_cli.py -k static_path` | One passed, six deselected in the focused isolation run. The complete suite also covers this control. |
| `python -m pip check` | No broken requirements found, exit 0. Python 3.13.17, SQLGlot 30.40.0, pytest 9.2.0, DuckDB 2.0.1 in the development environment. |
| Offline `pip wheel --no-index --no-build-isolation --no-deps` and `pip install --no-index --no-deps --target` | Built and installed v0.1.0. Final wheel SHA-256 `9c7d77daf91e8641163c07955348903879d7387b3972b49aa9af5b6b7872c205`. |
| Installed static CLI | Isolated Python with the installed wheel and pinned parser only, DuckDB unavailable and socket audit guard active. Ordinary 0, incomplete 3, parcel 3, statement-limit rejection 2 and declared grain 0. All returned v1.0. |
| Installed native CLI | `diagnose examples/generalized/sales.sql --manifest examples/generalized/sales.json` returned v1.3, exit 0. |
| Repository checks | `git diff --check` passed. The final working tree contains local T011 changes. |

Tools used included PowerShell, Git, ripgrep, file patches, Python, SQLGlot token/AST inspection, pytest, pip, wheel inspection and official Databricks documentation. Static investigations used no database connection, runtime LLM or network. Existing native suites exercised their own DuckDB paths. The [guide](../docs/guides/static-xray.md) links the dialect references used in designing the controls.

## Files and handoff

- Production edits in `src/tracesql/` comprise `static.py`, `static_sql.py`, `static_rules.py`, `report.py` and `cli.py`. New modules are `static_limits.py`, `static_templates.py` and `static_semantics.py`.
- Production tests comprise the targeted `test_static_analysis.py` expectation updates and new `test_static_enterprise.py` and `test_static_xray.py`. The feasibility oracle stayed at the approved checkpoint.
- `examples/static/` contains `parcel_scorecard.sql` and three actual exports in `reports/`. `docs/guides/static-xray.md` and the README describe the callable interface and CLI.
- Lifecycle records are this evidence file, `PROJECT_STATE.md`, `TASKS.md`, `HANDOFF.md` and `EVIDENCE_PACK.md`.

The workbench can now consume the stable scope and finding IDs, coded gaps, rule states and verified navigation ranges. Public worker supervision, host isolation, hard deadlines and deployment authorization remain open. T011 awaits owner review in Build.

## T011-F targeted remediation

The owner attributed the independent review to Sol Medium and the remediation to Astra. Remediation reasoning effort was not confirmed. This session manually applied the SQL golden-verification skill. The initial HEAD matched the approved checkpoint and all 22 intended unstaged paths were present.

| Review finding | Observed before correction | Verified correction |
| --- | --- | --- |
| S-01 High | The numeric left key joined to grouped string keys '01' and '1' produced at_most_one and suppressed the SUM warning. | Removed the grouped-key shortcut. Equijoin match counts remain unverified, including same-type and compound-key controls. Affected SUM retains conditional join_fanout. Grouping alone cannot certify comparison type or collation. |
| S-02 High | All three CASE FALSE reproductions reported completed and no_finding. | Denominator, THEN and ELSE proofs check for a searched CASE with an absent operand. All three simple forms yield partial. The paired searched forms retain no_finding. |
| S-03 Medium | The alias list over SELECT * produced a qualified_source reference to customer_id and completed. | Binding requires a known projection width, including agreement across set operands. Unknown stars preserve reads_scope and uncertain_projection. Dependent division and outer filtering are blocked. Ordinary explicit projections still bind. |
| S-04 Medium | In the supplied order both NOT IN examples reported unsupported and both division examples reported blocked. The shared mutable state lost earlier occurrence outcomes. | All four now report partial in both orders. Each scalar or window occurrence contributes its own outcome. Actual findings are retained even when coverage is partial. Uniform blocked and unsupported controls preserve those outcomes. |

Not-applicable is neutral. Partial absorbs other states. Differing limitations, or a limitation combined with a successful check, yield partial. Successful combinations take finding, observed, then no_finding in descending precedence. Join and outer-filter checks already accumulate partial limitations across joins and predicates. Grain and set operations assess one structural boundary per scope. Stars and comparisons retain every finding.

The new 23-case focused suite passed. An initial explicit-binding control combined a downstream denominator filter with division and expected a finding. The filter itself limits denominator reasoning. The corrected control checks the outer filter and unfiltered division separately. Full production verification passed 265 tests in 26.88 s. Feasibility passed 166 in 22.55 s. All 431 passed, including the original native contracts, static isolation, serializer exports and enterprise oracle.

The 232-line parcel report retained 21 scopes, 32 edges and seven findings. Its serialized SHA-256 remained ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2. All three representative JSON exports passed direct comparison. The static v1.0 fields and frontend navigation contract remain compatible.

An initial offline wheel build encountered an existing dist-info directory in ignored build scratch. Building from a fresh package-input copy succeeded. The installed package matched every production Python file byte for byte. The wheel SHA-256 was 850f70f83f8d5641f1771ecf71c4fa2cc1b949b191cffdf802f4a933bc378cb7. Installed CLI smoke returned static v1.0 with exits 0 and 3 and generalized native v1.3 with exit 0. Both static calls completed without importing DuckDB. Dependency and whitespace checks passed.

T011-F changed static.py, static_rules.py, static_semantics.py, the grouped-key expectation in test_static_xray.py, the workbench guide, this evidence record and the project/task status. It added test_static_remediation.py. Independent re-review and owner checkpoint approval remain pending.


## T011-R2 independent approval and checkpoint closure

The owner reports that independent Sol Medium review T011-R2 returned **APPROVE**, confirmed all four T011-F corrections and found no material regression. This approval is distinct from the Astra remediation recorded above. The owner reports final verification of 265 production tests, 166 feasibility tests, all 431 total, unchanged enterprise result (21 scopes, 32 dependency edges, seven findings, 92,734 serialized bytes, SHA-256 `ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2`), static v1.0 exports and native v1.1/v1.2/v1.3 compatibility. No additional local suites were run for checkpoint closure because production and test sources were unchanged after independent retest.

The owner explicitly authorized this commit and push. T011 is complete. Both SQL engines are feature-frozen except necessary integration, correctness and security fixes. Public worker containment, hard deadlines and target-host isolation remain outstanding shipping gates.
