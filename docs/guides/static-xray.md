# SQL Static Analysis workbench contract

Use `tracesql.static.analyze(sql, *, expected_grain=None)` for bounded Databricks SQL text. It returns a static v1.0 `Report` with a null execution engine. The parser runs locally. The caller supplies SQL and, optionally, the output dimensions expected from a single statement. The engine has no dataset, catalog, session configuration or physical plan.

```python
from tracesql.static import analyze

report = analyze(
    "SELECT o.region, SUM(o.units) AS units FROM demo.orders o GROUP BY o.region",
    expected_grain=["region"],
)
payload = report.to_json()  # sorted keys, indentation, terminating LF
```

Grain accepts a list or tuple of 1–32 distinct ASCII identifier names of up to 128 characters. Names are case-insensitive, identify output columns (including explicit aliases) and apply to the outermost SELECT. An omitted declaration disables the check. Duplicate names, invalid declarations and declarations for scripts with multiple statements yield structured rejections. Verified simple grouping keys are mapped back to projected output names. `observations[].missing` and `additional` are structural differences from the declaration. Actual uniqueness requires data.

Run `tracesql analyze examples/static/parcel_scorecard.sql --json` for the synthetic parcel investigation. Its expected exit code is 3. Supply `--grain region --grain day` for a composite grain on a single query. The CLI reads up to 32 KiB plus one byte before decoding UTF-8. The JSON path writes UTF-8.

The trusted local [web workbench](../../README.md#run-the-web-foundation-locally) sends `{"sql": "...", "expected_grain": ["region"]}` to `POST /api/static-xray/analyze`. A null or omitted grain disables that check. The endpoint requires a loopback peer and a matching loopback HTTP Origin. It caps the streamed JSON envelope at 222,208 bytes before decoding and delegates SQL and grain budgets to the static engine. Engine outcomes use HTTP 200 with the exact v1.0 JSON serializer output. Request failures use `{"error": {"code": "...", "message": "..."}}` with the applicable HTTP status. The endpoint is absent in public-demo mode.

## Rendering the report

Read `status`, `coverage`, `gaps[].code`, `statements`, `source_relations` and `findings` as separate fields. On every status, retain the reported evidence limits. The existing v1.0 top-level fields, types, evidence strings and CLI exit mapping are preserved. These additive static fields expose navigation, grain and per-rule results. Consumers should tolerate additional keys.

| Object | Workbench fields and meaning |
| --- | --- |
| Statement | `id`, `status`, `coverage`, `fragment`, `gaps`, `scopes`, `dependencies`. New `templates[]` entries carry `kind`, `transformation`, `fragment`. New `expected_grain[]` contains the normalized declaration. |
| Scope | `id`, `parent_id`, `kind`, `gaps`, `dependency_gap_scope_ids`, `column_references`. New `fragment` shows a representative projection, `navigation` locates it when verified, `joins[]` and `grouping` show logical clauses. `rule_states` and `observations[]` describe what was checked. |
| Graph | Containment uses `parent_id`. Dependency arrows run from the consumer's scope ID to `target_id`. Kinds are `reads_relation`, `reads_scope`, `uses_subquery`, `uses_set_operand`, `correlates_to` and `unresolved_input`. The last links to a gap ID or an opaque input scope. Reused CTEs have one definition and multiple incoming references. Key aliases by scope. |
| Column reference | The containing scope is the place of use. `source_scope_id` identifies where the source alias resolves. `target_id` identifies a relation or query scope. Resolution is qualified, correlated or bound to one known projection. Physical catalog columns remain unverified. Explicit aliases require a known projection width across set operands. A projection star keeps the width uncertain. Ambiguous, merged, unknown and opaque projections have coded scope gaps. |
| Finding | `id`, `rule_id`, `statement_id`, `scope_id`, `fragment`, optional exact `navigation`, `related_fragments`, `severity`, `confidence`, `evidence`, `assumptions`, `consequence`, `verification`, `limitations`. Use the fragment and consequence together to explain the trigger. Evidence classes include structural fact, conditional risk and schema-, data- or business-dependent interpretation. |
| Observations | `join_cardinality` carries the right alias and match bound, `set_operation` the operator, quantifier, branch widths and width status, and `declared_grain` the grouped output names and differences. Type compatibility of set operands requires schema evidence. |
| Provenance | Parser version, analyzer version, profile, normalization description and SHA-256 of normalized SQL when admitted and available. Rejections from resource limits omit the digest. Report IDs are deterministic for identical inputs and versions. Edits can change IDs. |

A scope's rule state is `finding`, `no_finding`, `observed`, `not_applicable`, `partial`, `blocked` or `unsupported`. Within a scope, not_applicable is neutral. Uniform blocked or unsupported occurrences retain their state. Partial is absorbing, and mixed limitations or mixed successful and limited checks yield partial. Among successful outcomes, finding precedes observed, which precedes no_finding. Actual findings remain individually navigable. Filter the findings by scope and rule to see them. Statement and report coverage retain the coarser v1.0 vocabulary. Unsupported statements carry gaps and have no semantic scope results. A completed statement means the bounded profile ran. Check the rule states before drawing conclusions about any particular construct.

| Status | CLI exit | Typical cause |
| --- | --- | --- |
| completed | 0 | Investigation completed within the supported profile, including advisory findings |
| incomplete | 3 | Missing input, limited binding, partial evaluation or mixed statement outcomes |
| unsupported | 3 | Unsupported statement, uncertain boundary or parser gap |
| rejected | 2 | Empty input, invalid encoding or grain, or a resource limit |
| failed | 1 | File I/O or an unexpected analyzer fault |

## SQL and source navigation

Named parameters `:name` and the simple brace spellings `{param}`, `{paramregion}`, `{paramdbname}`, `${param}` and `{{param}}` can represent unresolved inputs. In supported FROM/JOIN positions, the whole qualified relation becomes opaque, including prefixes, suffixes and multiple slots. The frontend receives the original excerpt as one `identifier` with transformation `opaque_relation`. A named argument inside `IDENTIFIER(...)` has kind `identifier_argument`. Scalar slots in supported comparison, arithmetic, THEN, ELSE and LIMIT positions become unbound parameters. A bare brace projection could inject an expression or column list and produces an unsupported-template gap. The engine does not expand macros, evaluate parameter values or recursively analyze template text.

String literals and comments keep their SQL meaning. A simple brace name in a backtick-quoted relation is treated as uncertain because the caller's template system may process it. A literal brace in a quoted column or text does not create an input. Unsupported placement, compound template expressions, ambiguous boundaries, procedural scripts, recursive CTEs, semi/anti inputs, opaque table functions and schema-dependent columns limit coverage. SQLGlot's regenerated fragments can change quoting, expression spelling or case.

Normalize the editor buffer by dropping one leading BOM and converting CRLF and CR to LF. Exact ranges use zero-based Unicode **code-point** offsets, with an exclusive end. Convert code points to UTF-16 code units before passing them to a JavaScript editor, and map normalized positions to the original buffer if it retains CRLF or a BOM. Verify `normalized[start:end] == fragment.sql` in code-point space. Statement ranges start at the first statement token. Leading comments can lie outside the range. A scope's exact range selects its representative projection.

Only navigate directly using a source fragment with `start` and `end`. Finding and scope navigation verifies a token sequence anchored by parser positions against the original tokens, including shifts from earlier template replacements. A span that crosses a replacement or cannot be verified has null navigation. Use its scope and statement as fallback. `regenerated` fragments have no source offsets. A precision ending in `_prefix` explicitly marks a shortened excerpt, with any range covering only the displayed prefix.

## Rule coverage

| Rule ID | Evidence and supported decision | Boundary |
| --- | --- | --- |
| outer_join_null_rejection | Conditional. Direct comparisons, IS NOT NULL, supported OR and conjunctive WHERE terms on a NULL-extended side. | ON conditions stay with the join. Binding gaps, complex predicates and multi-join RIGHT/FULL contexts restrict coverage. |
| join_fanout | Conditional. INNER/LEFT direct equijoin conjunctions can repeat a prior input's projected SUM. The join and affected measures are linked. Grouping alone leaves matches per row unverified because JOIN comparison can coerce keys or apply different equality semantics. | Requires qualified keys and a plain SUM input. DISTINCT and windowed SUM are outside this measure check. Counts and business impact need data. |
| null_comparison | Structural. Ordinary equality or inequality to literal NULL yields UNKNOWN. | IS NULL and null-safe equality have separate semantics. General comparisons do not establish operand nullability. |
| not_in_null | Structural for an explicit scalar NULL list member. Schema-dependent for a direct subquery key whose filter does not establish non-NULL output. | Positive IN, tuple membership and complex subquery output have different or limited coverage. |
| division_zero | Structural for literal zero. Data-dependent for a numeric column or supported COALESCE denominator. Simple NULLIF, searched CASE and projection filters can guard division. A simple CASE operand prevents the searched-CASE guard proof and can leave division coverage partial. | Complex denominators and branch guards can be partial. Runtime, operand types and ANSI settings affect outcomes. |
| declared_grain | Business-dependent. Compares simple bound grouping dimensions with declared output names. | No duplicate counts. Expressions, grouping sets, stars and ambiguous projection names limit the check. |
| select_star | Structural. Bare or qualified projection stars depend on input schema. | COUNT(*) does not expand the output schema. |
| temporal_join | Data-dependent for one explicit INNER/LEFT key join with the same DATE or TIMESTAMP cast on a left point and both right endpoints, using inclusive lower and exclusive upper comparisons. | Undeclared calendars, untyped endpoints, inferred missing bounds, open-ended intervals and actual overlaps are outside this detector. |
| window_order_ties | Data-dependent for ordered ROW_NUMBER. Equal partition/order tuples can change row numbering. | RANK and DENSE_RANK assign peers equal ranks. Actual ties and key uniqueness require more evidence. |
| set_operation | Structural observations for positional UNION/EXCEPT with ALL or DISTINCT. Branch links and explicit widths support exploration. | UNION ALL retains multiplicity. EXCEPT ALL subtracts matching multiplicities. DISTINCT removes duplicates. Star widths, type compatibility and resulting row counts need other evidence. |

Dialect references cover [NULL semantics](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-null-semantics), [division](https://docs.databricks.com/aws/en/sql/language-manual/functions/slashsign), [ROW_NUMBER](https://docs.databricks.com/aws/en/sql/language-manual/functions/row_number) and [set operations](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-setops).

## Budgets and runnable exports

| Per investigation | Default | Structured limit code |
| --- | ---: | --- |
| Raw UTF-8 SQL bytes | 32 KiB | input_byte_limit |
| Statements / original tokens | 8 / 4,096 | statement_limit / token_limit |
| Delimiter and CASE nesting | 32 | nesting_limit |
| AST nodes / AST depth | 4,096 / 64 | ast_node_limit / ast_depth_limit |
| Query scopes / dependency edges | 128 / 256 | scope_limit / dependency_limit |
| Findings | 128 | finding_limit |
| Characters per SQL fragment | 512 | precision ending in _prefix |
| Pretty JSON including final LF | 256 KiB | report_byte_limit |

Resource rejections discard partial evidence. The serialized-size check stops counting as soon as the budget is crossed. API limits are in-process. Public admission still requires bounded request streaming, worker supervision, hard whole-job deadlines and target-host resource and isolation verification.

Actual exports below are regression-checked against the serializer. Each file is a complete workbench payload.

- `SELECT s.* FROM demo.yard AS s` produces one projection-star finding. [Completed JSON](../../examples/static/reports/completed.json)
- `SELECT t.k FROM db_{paramregion}.events AS t WHERE t.k = NULL` retains literal comparison semantics alongside the unresolved input. [Incomplete JSON](../../examples/static/reports/incomplete.json)
- Nine repetitions of `SELECT 1;` exceed the statement budget. [Rejected JSON](../../examples/static/reports/rejected.json)
- The two-statement parcel scorecard exercises reusable scopes, opaque inputs and an independent statement. [Synthetic SQL](../../examples/static/parcel_scorecard.sql) · [Hand-labelled checks](../../tests/production/test_static_enterprise.py)

## Syntax diagnostic contract

Read `statements[].gaps[]` and top-level `gaps[]`. A syntax record adds `category`, `diagnostic_code`, `statement_id` and `guidance` to the existing gap. Use `detail` for the explanation. The ordinary gap `code` retains its compatibility meaning, including `parse_error`, `token_error` and `unmodeled_statement_boundary`. The additive fields follow the static v1.0 extension convention. Older reports can lack them.

| Field or value | Consumer behavior |
| --- | --- |
| `category: malformed_sql` | Report the specific structure established by the checker. |
| `category: parser_failure` | Explain that the configured parser could not assess the input. Target-database validity remains uncertain. |
| `diagnostic_code` | Use for stable grouping. Recognized codes are `wildcard_alias`, `missing_projection`, `empty_projection_item`, `empty_function_argument`, `missing_join_condition`, `missing_where_condition`, `missing_having_condition`, `empty_join_using`, `empty_group_by`, `missing_alias`, `scalar_cte_body`, `unmatched_delimiter`, `trailing_projection_comma`, `missing_table_alias`, `reserved_table_alias`, `empty_group_item`, `empty_order_item`, `empty_using_item`, `invalid_using_item`, `using_parentheses` and `trailing_function_comma`. Generic parser failures retain the adapter's gap code. |
| `statement_id` | Select the reported statement, e.g. `s2`. Null means attribution is unavailable. Syntax assessment precedes scope construction. |
| `fragment.precision: exact_token` | Underline the verified nonempty source token. It identifies relevant text, which may be the introducer of a missing condition. |
| `fragment.precision: insertion_boundary` | Show a caret or gutter marker at the zero-width position. The excerpt is empty and `start == end`, including at EOF. |
| `fragment.precision: statement` | Navigate to the statement and describe the location as approximate within it. |
| `fragment: null` | Show the diagnostic without source navigation. |

Static offsets count Unicode code points from zero in the submitted text after removing one leading BOM and normalizing CRLF and CR to LF. End offsets are exclusive. `line`, `column`, `end_line` and `end_column` use one-based coordinates, with the end at the same exclusive boundary. `fragment.sql` holds the original normalized slice. A replacement made for parsing contributes an exact anchor only in unchanged source text. A repeated token is identified by position. Excerpts over 512 code points are ineligible for a syntax range.

Use the analyzed buffer and provenance digest. Disable navigation on stale input. Validate bounds and compare the slice with the excerpt before converting both offsets to UTF-16. The existing `sourceRange` helper handles nonempty ranges. T012-B-S-UI needs a separate zero-width conversion after verifying buffer identity and bounds. Keep a statement-level location out of token-level underlining. Display unrecognized future codes using the supplied detail and guidance.

A single malformed statement normally returns `unsupported`. A script containing a failed statement and independently assessed statements returns `incomplete`. Each affected statement stops before emitting scopes, dependencies or findings. An unclosed quote can prevent reliable tokenization of the entire script. `completed` describes completion of the supported static checks. Database execution, complete grammar validation and catalog binding require separate evidence.
