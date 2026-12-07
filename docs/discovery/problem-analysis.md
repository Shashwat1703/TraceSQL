# TraceSQL independent problem investigation

8 December 2026 · T007-A · Understand in progress

**T007-B revision note.** The sections below preserve the independent investigation as originally recorded. The owner subsequently supplied a monthly sales reconciliation, described a whole testing cycle of one to five days, and clarified that SQL-only review has independent value. The two additional competitor leads strengthen the evidence of overlap in file-based debugging. See the [owner feedback, expanded candidate register and proposed evaluation](owner-feedback.md) for the revised assessment and outstanding decisions.

## 1. Executive summary

The owner can already isolate a suspicious join by rewriting a query. The costly part is doing that repeatedly while preserving the original meaning, especially when the query is unfamiliar. A useful outcome would be a defensible answer to “at which expression did this order stop contributing as expected, and what evidence can I show its author?”

The category already exists. Dequery advertises intermediate inspection and row tracing, and Databricks profiles expose operator row counts. A dedicated tool merits further discovery if it saves the owner time **including extract preparation** or produces a better explanation than those workflows. A credible distinction to investigate is connecting a Databricks SQL passage, a user-stated expectation, and a small reproducible example while showing the limits of the evidence. Demand and distinctiveness remain hypotheses. [Dequery](https://dequery.io/) · [Databricks query profiles](https://docs.databricks.com/aws/en/sql/user/queries/query-profile)

## 2. Problem definition

**Owner report.** Validation work involves analytical Databricks SQL, often written by someone else. Missing rows, unexpected duplicates, missing values or incorrect metrics prompt the owner to split SQL, execute intermediate queries and inspect inputs. Frequency, time spent and financial impact are unknown.

**Workflow inferred from that account.** A validator identifies a discrepancy, determines the intended unit of output (the *grain*, such as one row per order), picks an affected key, maps the relevant query branches, preserves their dependencies, and compares rows and metric contributions before and after a suspect operation. They then decide whether the observed change violates the requirement and explain it to the author. The owner confirmed the decomposition and inspection steps. This fuller sequence needs their review.

Reconstructing CTE dependencies, repeating counts and tracing the same key across aliases are candidates for assistance. Deciding whether cancelled orders belong in revenue, which date defines a month, or whether repeated keys represent valid line items requires a business rule. Sometimes the cause precedes the query altogether, such as a late source extract. A useful investigation can end with “the input already lacks that order.”

## 3. Target users and workflows

| User | Likely starting point and task | Evidence they may need |
| --- | --- | --- |
| Validation or QA professional | Reconcile a result against a control total and explain a mismatch to its author. This is closest to the owner's account. | The smallest example that reproduces the discrepancy and identifies the affected key. |
| SQL developer | Hypothesis: compare results after modifying a join or filter in unfamiliar SQL. | The original expression and a repeatable check before changing it. |
| Data engineer | Hypothesis: distinguish a transformation issue from a late dimension or mismatched snapshot. | Source identity, time coverage and multiplicity on both sides of a join. |
| Data analyst | Hypothesis: explain a changed dashboard total when definitions vary by team. | Plain-language effect on the metric, intended denominator and contributing records. |

Evidence for these other roles comes from reasoning about their tasks. No additional users were interviewed. An author debugging in a connected warehouse may prefer their existing editor. A reviewer working from SQL alone has different access and less evidence.

## 4. Existing solutions and differentiation

| Approach | Documented capability or owner practice | Overlap and remaining question |
| --- | --- | --- |
| Manual SQL slices | Owner executes intermediate queries and compares data. | Flexible and close to the original environment. Could a reusable checklist or saved queries remove enough repetition on their own? |
| SQLFluff | Rules cover ambiguous constructs, references and structure. | A static warning list duplicates linting. Can a finding point the validator to a specific key comparison? [Rule reference](https://docs.sqlfluff.com/en/stable/reference/rules/) |
| SQLGlot | Parses and translates dialects including Databricks and exposes expression and lineage APIs. | Extracting names or displaying a syntax tree has precedents. Translation alone cannot certify equal outputs in another engine. [SQLGlot documentation](https://sqlglot.com/sqlglot.html) |
| Databricks query profile | Displays a run's operators, row counts and costs and explicitly helps locate exploding joins. Access depends on permissions. | A strong baseline when a run is available. An execution plan explains how a query is processed. A runtime count adds evidence, but the intended business grain still comes from the user. [Query profile](https://docs.databricks.com/aws/en/sql/user/queries/query-profile) |
| dbt data tests | Tests express expectations such as uniqueness or referential integrity and can retain failures. | A known recurring rule may be better served by a test. For an unfamiliar query, which clause first violated that rule can still require investigation. [Data tests](https://docs.getdbt.com/docs/build/data-tests) |
| Unity Catalog lineage | Tracks upstream and downstream assets and column dependencies across Databricks workloads. | Useful for locating an upstream source. Knowing a metric uses a column leaves open which records contributed to this month's discrepancy. [Unity Catalog lineage](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage) |
| SQL debuggers | Microsoft's T-SQL debugger exposes breakpoints and local variables. Dequery advertises inspecting joins, groups, windows and contributing rows through CTEs. | Procedural stepping addresses a different unit of work. Dequery directly overlaps the proposed analytical workflow. Its Databricks fidelity and extract workflow were not established here. [Microsoft debugger](https://learn.microsoft.com/en-us/sql/ssms/scripting/transact-sql-debugger) · [Dequery](https://dequery.io/) |
| Databricks Genie Code | Generates and runs code, debugs errors and uses workspace catalog context. | An analyst can already ask for and run diagnostic SQL. A possible advantage would be repeatable evidence tied to a supplied extract. Compare the full effort against asking Genie in the existing workspace. [Genie Code](https://docs.databricks.com/aws/en/genie-code) |

A step viewer, AI explanation or source list alone offers little grounds for an originality claim. The most informative comparison would give the owner the same synthetic discrepancy with their usual tools and with the proposed workflow, then ask a second reader to reproduce the explanation.

## 5. Static analysis possibilities and limitations

- **Syntax.** An unmatched closing parenthesis in a complete, rendered statement can be localized without data. A parser rejecting valid dialect syntax, an unexpanded template or a partial paste should be reported as an analysis limitation until distinguished from an actual syntax error.
- **Structural fact.** An explicit cross join and the location of a WHERE predicate are visible. In a left join, a subsequent condition requiring the right-side status to equal a literal rejects null-extended rows. That implication holds even if every input row happens to match. A predicate that also accepts a null status changes the conclusion. [Databricks NULL semantics](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-null-semantics)
- **Valid but suspicious.** DISTINCT after a join may hide repeated projected rows or deliberately produce a list of customers. A cross join can intentionally generate a calendar. Report the expression, condition under which it matters and one way to check it. Treating each as a defect would waste the validator's time.
- **Schema-dependent.** An unqualified column may resolve to one or several inputs. Column existence, expansion of a star, coercion and whether a relation is a view can require catalog definitions, types and session context. Column names alone establish none of these.
- **Data-dependent.** SQL reveals the join keys. Actual missing partners, duplicate matches, null counts, tied rankings and their effect on a sum require values or trustworthy constraints. A clean sample cannot establish uniqueness over all records.
- **Business-dependent.** Neither syntax nor successful execution identifies the approved metric, correct reporting period or intended population. A wrong but plausible join to the billing customer instead of the ordering customer can pass every structural check.

## 6. Data-backed analysis possibilities and limitations

**Identify inputs before requesting extracts.** Walk each query scope: a CTE name refers to its definition within its scope, a correlated subquery can refer to an outer alias, and two aliases can refer to one physical source. A schema-qualified name might resolve to a view. A session-created view, dynamic identifier, parameter, unqualified name or user-defined function can hide dependencies. An unresolved name should yield a request for the missing definition or context. Requesting a view's output can support analysis downstream of that boundary, while its underlying sources remain unknown.

**Follow a business key as well as counting rows.** Suppose orders A and B enter an inner join. A matches two price rows and B matches none. Two rows enter and two leave. Counting distinct orders changes from two to one, and listing the matching pairs explains both symptoms. This is a hypothetical example. On aligned extracts one could confirm the matches and sum A's contributions before and after the join. Whether both prices belong requires a pricing rule. For outer joins, distinguish a missing partner from a matched row whose payload is null.

**Trace logical transformations.** Nested queries form branches. Isolating one branch must preserve upstream filters, correlations, window partitions and the order of aggregation and filtering. Restricting to one key before a ranking operation can change its rank. Physical operators in an optimized plan may combine or reorder work. A logical checkpoint should be tied to a SQL passage without claiming it was executed as a separate production step.

**Set limits on provenance.** A join output can have two parents, a grouped total many contributors, and a window value can depend on other rows even while its output keeps the original grain. DISTINCT can merge indistinguishable projected rows. Without stable source identities, evidence can establish a value combination and its multiplicity while individual copies remain indistinguishable. For a missing row, look for the last checkpoint that contained the key and the predicate or missing partner that excluded it.

**Bound reproduction claims.** Compare schema, data types and precision, null encoding, related keys, snapshot times and filter coverage across files. Independent samples can manufacture unmatched keys or remove a competing window row. Also account for runtime version, timezone, cast/error settings, custom functions, parameters and nondeterministic ordering. A local run can establish behavior on those inputs under its recorded semantics. Equivalence to Databricks would require independent reference results on the same inputs and settings for the constructs claimed. Even matching totals can hide different keys. Expected business behavior needs its own reference. No such execution or comparison took place here.

## 7. Edge-case catalogue

Synthetic thought experiments only. The fourth column specifies data needed to establish impact. The last identifies the business input needed to judge correctness.

| Scenario and possible symptom | Why manual diagnosis is difficult | What SQL alone shows | Data needed | Business question |
| --- | --- | --- | --- | --- |
| 1. Orders inner-join an incomplete customer list | Missing orders disappear before the final total | Join and keys | Unmatched order keys and snapshot coverage | Should guest orders survive? |
| 2. Right-side status filter after left join | A later filter changes which preserved rows survive | Null-rejecting condition | Unmatched rows entering filter | Are unmatched orders eligible? |
| 3. Two historical prices match one order | Both price rows look individually valid | Join predicates and date bounds | Matching intervals per order | Which effective price applies? |
| 4. Order ID repeats across stores | Accidental cross-store matches look plausible | Store absent from join | Key pairs and store IDs | Is order ID unique within a store? |
| 5. One lost key offsets another duplicated key | Total row count stays constant | Join risk only | Per-key counts on both sides | Which key must survive exactly once? |
| 6. NULL in exclusion list affects NOT IN | An unrelated null can suppress nonmatching values | Operator and possible unknown result | Null presence and nonmatching values | How should unknown exclusions behave? |
| 7. Missing discount counted as zero | Average changes despite identical row count | COALESCE before average | Null count and both denominators | Is missing discount unknown or zero? |
| 8. COUNT of nullable note used as order count | Orders remain visible while count drops | Count targets a column | Rows with null notes | Does every order count? |
| 9. Order-level amount summed after joining lines | Final grouping hides inflated contributions | Sum follows join | Amount repeated per line | Is the amount per order or per line? |
| 10. Monthly averages averaged across stores | Each intermediate average looks reasonable | Aggregation of averages | Store populations and totals | Should stores or orders have equal weight? |
| 11. Latest event chosen among timestamp ties | Repeated runs may happen to agree | Window ordering expressions | Tied timestamps per partition | Which event wins a tie? |
| 12. Running total partition omits account | Discrepancy may begin only at second account | Partition columns | Multiple accounts in partition and contributions | Where should totals restart? |
| 13. Month ends at midnight on the last day | Boundary records are sparse | Comparison and literal | Timestamp type, timezone and boundary rows | Which timezone defines the reporting day? |
| 14. DISTINCT masks two legitimate events | Projected fields conceal event identity | Deduplication after projection | Original event identifiers and projected values | Are events or unique customers counted? |
| 15. CASE classifies a refund as a sale | Both branch predicates can match | Branch order and possible overlap | Values satisfying both predicates | Which classification takes precedence? |
| 16. A filter inside a correlated subquery references an outer alias | Similar names obscure which row is tested | Scope if names resolve | Schema plus a distinguishing inner/outer pair | Should the rule apply to parent or child? |
| 17. Independently sampled files suggest missing products | SQL and engine can both be correct | Nothing about sampling | Extract manifest, related keys and aligned snapshots | Was the product required at that time? |
| 18. Incomplete pasted statement appears invalid | Copy boundaries can resemble a syntax error | Unbalanced syntax in supplied text | No rows needed, complete SQL needed | None to diagnose syntax |
| 19. Casting a text key merges leading-zero IDs | Original representations vanish before join | Cast is visible | Types and distinct values before/after cast | Are leading zeros significant? |

For ranking, Databricks documents that a nonunique ordering can make row numbering nondeterministic. For exclusions, its NULL reference explains the behavior of membership conditions. [Ranking semantics](https://docs.databricks.com/gcp/pt/sql/language-manual/functions/row_number) · [NULL semantics](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-null-semantics)

## 8. Candidate requirements

| Area | Basis | Candidate to validate |
| --- | --- | --- |
| Functional | Owner objective | From SQL alone, identify a risk, its possible consequence and a verification step. With extracts, identify required sources and explain where a supported operation changed records or metrics. |
| Usability | Recommendation | Start from a symptom and optionally an expected key or metric. Show the exact SQL passage and one concrete example the reviewer can discuss with the author. |
| Correctness | Owner priority and recommendation | Label structural findings, extract observations and owner expectations separately. Indicate unsupported expressions, ambiguous sources, snapshot and engine limits wherever they affect a conclusion. |
| Security and privacy | Owner constraint | Use synthetic or approved public materials only. Exclude employer SQL, production data, proprietary schemas and credentials. |
| Data handling | Recommendation | Clarify permissible processing location, retention and deletion before asking for files. Treat submitted SQL as untrusted and constrain any future execution to authorized read-only inputs. |
| Nonfunctional | Recommendation | Make observations repeatable given the same inputs and settings. Identify incomplete analysis and retain sufficient context to reproduce a finding safely. |
| Performance | Recommendation | Measure total time including gathering related extracts, import, analysis and inspection. Large many-to-many joins can grow far beyond source size. Flag truncated results and keep partial counts distinct from totals. |
| Success measures | Recommendation | On comparable synthetic cases, measure time to first correctly localized discrepancy, manual query edits, correct explanations out of cases attempted, unsupported cases correctly disclosed, and false alarms on intentionally valid SQL. Include whether a second reader can reproduce the result. Baselines and thresholds need owner input. |

## 9. Assumptions and feasibility risks

The owner has identified one real workflow. Frequency across teams, willingness to prepare extracts and value over a notebook remain unmeasured. The two modes may serve different users, or be successive steps in one investigation. A broad risk list might increase work unless it connects directly to the symptom.

Reproducing a whole warehouse script competes with a one-month solo schedule and 60–70 owner hours. Codex implementation time does not supply business definitions or an independent correctness reference. A narrow demonstration can reveal a real effect, but carefully constructed synthetic examples can also exaggerate generality. Deliberately valid lookalikes, incomplete inputs and cases with no defensible conclusion are important comparisons. No support matrix, architecture, scope or stack has been approved.

## 10. Prioritized questions for the owner

1. Using invented names and values, what single discrepancy would you most want explained? What does one correct output row represent, and how would you know the answer was right?
2. For a case like that, what do you do today, which tools or saved checks can you actually use, and roughly how long do preparation and diagnosis each take? What step costs the most?
3. Could you readily supply synthetic extracts that contain all related records for one example at the same point in time? What would you know about types, source coverage and keys, and where could those files be processed?
4. Would a SQL passage plus affected-key counts settle the investigation, or do you need contributing records or agreement with a Databricks run? Could you obtain a reference result on synthetic data?
5. If you had only the SQL, which verification suggestion would still save work? How much time saved, or what improvement in handoff quality, would make you choose this over your current tools?

## 11. Research sources and verification limitations

Primary documentation and vendor materials are linked beside each comparison and semantic claim. Public web research on 8 December 2026 used the existing web tool. No additional permission was requested. For Dequery the direct page returned no readable body, so its description comes from the indexed excerpt of the vendor's page. Product coverage, availability in the owner's workspace, and relative effectiveness were not tested.

The business account comes from the owner. Other user workflows, scenarios, candidate requirements and competitive opportunities are analytical hypotheses. No production materials, interviews beyond the supplied account, datasets, SQL executions, benchmarks or prototype results underpin these findings. Independent investigation ends here pending owner feedback.
