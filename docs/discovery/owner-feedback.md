# Owner feedback and expanded requirements investigation

T007-B · 8 December 2026 · Understand in progress

## What the owner clarified

The owner describes a validation workflow that starts with reading unfamiliar SQL, tracing joins, subqueries and transformations, and executing sections independently. They compare row counts and distinct business keys, inspect affected records, validate the aggregation grain and KPI calculations, then communicate evidence to the developer. The owner's estimate of **one to five days** covers the whole testing and debugging process and varies with grain, size and KPIs. It supplies neither a measured diagnosis baseline nor an estimate of time TraceSQL could save.

Two settings matter independently. A reviewer with SQL alone needs to understand a script and choose an informative check. A reviewer with complete synthetic inputs can also investigate actual contributions. Enterprise extracts may be costly, partial or unavailable. Discovery and evaluation may use only synthetic or approved public material. The owner can prepare synthetic keys, types and expected outcomes. Approval of a business rule is still a separate input.

## Sales reconciliation and evidence for a developer

The intended reporting grain is **Month × Product × Territory**. Transaction ID is the identity for tracing contributions *before* that grouping. The following is arithmetic derived from the owner's invented example. It is a proposed reference for future evaluation. No SQL was executed.

| Transaction | Customer | Source sales | North mapping matches | Joined contribution | Change |
| --- | --- | ---: | ---: | ---: | ---: |
| T001 | C001 | 10,000 | 2 | 20,000 | +10,000 |
| T002 | C002 | 20,000 | 0 | 0 | −20,000 |
| T003 | C003 | 5,000 | 1 | 5,000 | 0 |
| **Total** | | **35,000** | **3** | **25,000** | **−10,000** |

Three source rows become three joined rows, but distinct contributing transactions fall from three to two. Counting matches from the **source** preserves T002 as evidence even though it is absent from the inner join. Counting a non-null mapping identity distinguishes zero matches from the single null-extended row in a diagnostic left join. The two C001 mappings are identical in the supplied fields, so their multiplicity is known even though the two copies have no separate identities.

A proposed diagnostic would cite the original join clause, list per-transaction matches and amounts, reconcile the signed differences, then show their effect within each supplied month and product. A separate check would compare grouped output to its declared grain. The example supplies neither month nor product values, so it establishes the cross-group total only. A unique grouped output can still contain an inflated sum. Deduplication, allocation across mappings, exclusion or routing to an unknown territory each needs an approved policy.

A reproducible finding would carry the input version, column types, relevant parameters, SQL passage, diagnostic SQL and expected comparison. A future run could label an effect **observed on these extracts**. Production impact would need comparable production evidence obtained by an authorized user. Business correctness would additionally need the KPI and mapping rules.

## Standalone SQL X-Ray and extract preparation

With only SQL, a reviewer could locate the expression that constructs the monthly KPI, follow its amount through nested scopes, identify the customer join and see how repeated matches *could* change the sum. Useful output would point to the exact expression, explain the condition that makes the risk real, and suggest a read-only check of mapping multiplicity and unmatched customers. Someone without execution access can still explain the dependency or send the check to a colleague. They cannot establish that T001 or T002 exists from SQL alone.

A source inventory should distinguish physical relations, CTEs, derived tables, temporary objects and unresolved names. Column suggestions should include fields used indirectly in joins, filters, partitions, ordering, grouping and calculations, plus optional identifiers for tracing. An unresolved view, star expansion, template or ambiguous reference can require schema or rendered SQL. Where confidence ends, list the missing metadata before suggesting a narrower extract.

For the sales case, a candidate extraction suggestion would request transaction ID, customer, month or its date source, product and amount, plus **every** relevant mapping row, its customer and territory, and effective dates if the join uses them. Preserve duplicates, types, nulls, unmatched source rows and a consistent snapshot. A distinct customer list may help select mapping rows, but applying the original inner join while exporting transactions would erase T002 before investigation.

Reducing columns is often easier to justify than filtering rows. Pulling only an affected key before a window may remove its ranking peers. Trimming effective dates may hide an older still-valid mapping. Restricting a denominator can change every percentage. Suggest row restrictions only with an explanation of which populations each operation needs. Offer a broader extract or a partial conclusion where equivalence is uncertain. Proposed extraction SQL is for user review. Generation, execution and engine equivalence are separate claims.

A future command-line or CI check could make the SQL-only workflow repeatable if it gives stable finding identifiers, clause locations and coverage for each statement. An unsupported statement or unresolved parameter should have a distinct outcome from a clean analysis. Whether a finding should block a change is an owner policy. Keeping this an investigation candidate leaves delivery and enforcement open.

## Expanded candidate register

Each row separates the evidence needed to detect a pattern from the authority needed to call its outcome wrong. “Candidate” means retain for consolidation. Deferral refers to the named stronger claim only.

| Area and user value | Inputs needed | Static evidence | Data evidence | Business rule needed | False conclusion risk and disposition |
| --- | --- | --- | --- | --- | --- |
| 200–300-line scripts: orient a reviewer | Full synthetic script, statement boundaries | Locate KPI, scopes and references | Values only for impact | Which KPI matters | Length poorly measures complexity. Candidate for representative evaluation. |
| Deep derived tables and CTEs: follow an amount | Full nested scopes, alias definitions | Trace visible bindings and reused CTEs | Check contributions at logical boundaries | Which transformation is expected | Shadowed names can bind differently. Candidate with explicit gaps. |
| Databricks syntax: avoid misleading diagnostics | Target dialect, relevant runtime/settings and syntax | Classify recognized and unrecognized forms | Reference run for semantics | Intended transformation if ambiguous | Successful parsing can mask semantic drift. Candidate for explicit dialect coverage. |
| Unresolved templates: identify missing context | Template position, binding types or rendered text | Locate unresolved fragments and affected scopes | Bound values for impact | Approved parameter meaning | A placeholder can replace a whole relation. Candidate for disclosure, defer guessing values. |
| Multiple statements: find dependencies | Statement order, session objects and parameters | Separate statements and trace visible definitions | Session state for observed results | Which output matters | Inspecting statements independently can bind the wrong view. Candidate for inventory, defer unrestricted script replay. |
| Temporal joins: explain duplicate or missing matches | Join keys, event dates, validity columns and types | Locate interval predicate and inclusivity | Compare intervals and matches at the event time | Endpoint convention, priority, allowed overlaps | Overlap outside an event's date has no effect on it. Candidate. |
| Incorrect grain: explain a plausible KPI | Intended grain, grouping keys and metric expression | Compare declared grain to visible grouping | Distinct keys, multiplicities and per-group totals | Approved grain and additive dimensions | Extra grouping key may be functionally dependent. Candidate. |
| Arithmetic cancellation: reveal hidden errors | Signed contributions, expression types and units | Highlight offsetting terms or repeated expressions | Break the net into positive and negative changes per key | Which offsets are legitimate | Legitimate reversals cancel too. NULL, rounding and overflow can invalidate simplification. Candidate for explanation. |
| Division by zero: locate vulnerable denominators | Expression, guards, types and engine settings | Literal zero or potentially zero denominator | Zero counts at the actual aggregation grain | Return null, suppress, flag or another policy | A nonzero input column can sum to zero. Candidate, defer automatic fixes. |
| Date-identifier arithmetic: spot boundary errors | Column types, encodings and calendar | Flag arithmetic on apparent date IDs | Compare month-end, year-end and leap-day examples | Calendar versus fiscal or trading-day rule | A numeric day sequence may permit subtraction. Candidate as conditional warning. |
| Incorrect KPI formula: reconcile a definition | Formula, units, populations and approved definition | Show numerator, denominator and filters | Compare per-group contributions with known outcomes | Authoritative formula, exclusions, rounding | A plausible expression may compute a different valid KPI. Candidate for rule-based comparison, defer autonomous verdict. |
| Mixed-type comparisons: explain changed matches | Operand types, cast rules and settings | Locate explicit casts and potential coercions if types resolve | Identify collisions, failed casts or changed matches | Whether identifiers such as 01 and 1 are equivalent | Names and apparent numeric values do not establish types. Candidate. |
| NULL-sensitive inequality: explain disappearing rows | Predicate and nullability | Show why ordinary inequality can yield unknown and a WHERE clause excludes it | Count unknowns alongside true and false outcomes | Whether unknown values belong | Compound OR or explicit null handling can retain a row. Candidate. |
| Predicate what-if: identify a condition's contribution | Full expression, input scope and a specified alternative | Explain logical dependencies and alternative meaning | Compare keys and metric with one controlled change | Whether alternative eligibility is valid | Effects overlap and do not necessarily add. Candidate for bounded comparison, defer automatic repair. |
| Partial analysis: retain trustworthy findings | Statement spans, dependencies and unsupported boundaries | Mark independent scopes examined and downstream gaps | Confirm only within a reproducible supported portion | Which missing result matters to user | Treating an opaque subquery as empty creates false downstream evidence. Candidate. |
| Diagnostic SQL: shorten evidence handoff | Original fragment, dialect, schemas, key and snapshot | Suggest a scoped query and list assumptions | Replay and compare matches, counts and totals | Which expectation is being checked | Moving a filter or deduplicating during diagnosis can erase the defect. Candidate for reviewable read-only suggestions. |

## Revised competitive assessment

Both leads were supplied for T007-B. These are publisher descriptions inspected through the existing web research tool. Neither product was installed or run.

- **SQL Visual Debugger.** The listing describes stepping through supported SELECT and WITH queries in VS Code, inspecting intermediate tables, tracing rows, reviewing join matches and using CSV or Excel input. It also describes warnings for repeated rows in totals. This overlaps both extract-based inspection and part of the proposed KPI evidence. A fair comparison would ask whether each workflow explains *both* offsetting effects, accounts for intended grain and yields a replayable diagnostic. [Publisher listing](https://marketplace.visualstudio.com/items?itemName=arieldev.sql-visual-debugger)
- **DeSQL.** The authors describe a Spark SQL research artifact for interactive inspection of query parts and associated intermediate data, analogous to watchpoints. This establishes relevant prior work on inspecting distributed SQL execution. The repository description alone does not establish its coverage of Databricks-specific semantics, SQL-only risk checks or the owner's handoff workflow. [Authors' repository and paper reference](https://github.com/SEED-VT/DeSQL)

The T007-A comparisons with Databricks profiles, linting, data tests, lineage, Dequery and Genie still apply. File input, intermediate inspection, step debugging and row tracing already have precedents. **Differentiation to evaluate:** can a validator start with a useful Databricks-aware SQL-only explanation, obtain appropriately scoped extracts if available, reconcile effects at an explicitly declared grain and hand the developer a diagnostic they can reproduce? Repeatable automated static checks might extend that workflow to review before execution. Neither novelty nor superiority has been demonstrated. [Independent investigation](problem-analysis.md)

## Proposed acceptance and measurement

These are recommendations for owner review. No fixture, product, benchmark or measured improvement exists for this evaluation.

| Question | Proposed method and review criterion |
| --- | --- |
| Does the sales explanation reconcile? | Require both T001 and T002, their 2 and 0 matches, the unchanged row count, distinct transaction counts 3 and 2, both signed changes and the −10,000 net. Preserve T003 as the control. Fail the case if a business-correct total is asserted without the policy. |
| Does detection identify the actual defect? | Prelabel synthetic cases with the responsible clause, affected keys and expected effect. Score correct clause **and** effect per applicable case. Report misses and unassessed cases separately. Include a 200–300-line nested example. |
| Are valid alternatives handled fairly? | Pair defects with valid lookalikes such as intentional multi-territory allocation or a guarded denominator. Count unsupported defect assertions per valid case and report conditional warnings separately. Propose zero definitive defect claims on the agreed valid controls. |
| Are unsupported constructs visible? | Insert a known opaque construct beside an independent supported statement and upstream of a dependent metric. Require correct span, reason, preserved independent finding and an explicit limit on that metric. |
| Does it save effort? | Compare equivalent unfamiliar cases using the owner's manual workflow and the assisted workflow. Rotate case/order to reduce learning effects. Record time to first correctly localized clause, total time through handoff, extract preparation minutes and manual SQL edits separately. Include abandoned cases. Agree a useful improvement after measuring a baseline. |
| Can another reader reproduce the result? | Give a second reviewer only the finding, synthetic inputs, settings and diagnostic. Require the same affected keys and signed contributions without coaching. Record edits and any missing assumptions. |
| Is static analysis useful on its own? | Withhold all data. Ask the reviewer to locate a KPI, explain one dependency, identify a conditional risk and select a diagnostic that distinguishes two plausible causes. Score each against a prewritten rubric and compare with reading SQL unaided. Require zero claims of observed row impact. |
| Can proposed extraction or automation preserve evidence? | Compare suggested extracts with a complete synthetic reference for a window or temporal case. Require equivalent relevant contributors or a stated coverage gap. For future automated checks, compare finding IDs, locations and unsupported outcomes across repeated checks of identical SQL. |

## Owner decisions and readiness

1. For the synthetic KPI, what should happen to duplicate, overlapping and unmapped mappings? Which transaction date determines month and territory, and what month/product values and approved per-group results should serve as a reference?
2. In the SQL-only workflow, what must a reviewer be able to explain or hand off for the session to be worthwhile? Would automated findings be advisory, and which, if any, justify failing a check?
3. Which synthetic script forms and Databricks settings best represent your work? Could you supply reference results on synthetic data for claims that depend on engine behavior?
4. Which extract details can a reviewer reliably supply (schema, keys, snapshot and coverage), and what processing or retention restrictions should apply? Where would preparing extracts cost more than running a diagnostic in place?
5. For a comparable synthetic case, what improvement in total effort or evidence quality would justify switching from your manual workflow?

**Assessment:** ready to consolidate owner-backed needs, conditional candidates and deferred claims into a reviewable requirements draft within Understand. The strongest anchor is reconciling transaction contributions at a declared reporting grain. The outstanding rules, reference cases and evidence threshold prevent sign-off on a business-correct answer or promised coverage. The next decision belongs to the owner.
