const rules = {
  join_fanout: ["JOIN Fanout", "Multiple JOIN matches may cause the same amount to be counted more than once.",
    "A JOIN can produce multiple output rows for one input row. If SUM uses an amount from that input, each matching row can carry the amount.",
    "The sum could be larger than intended when matches repeat an amount. Multiple matches may also be intentional.",
    "Count matches per input row on the JOIN keys. Check whether the repeated contributions match the intended output grain.",
    "One sale of 10,000 could contribute 20,000 to SUM if two mapping records match it."],
  outer_join_null_rejection: ["Outer JOIN Null Rejection", "A filter may remove rows that the outer JOIN would otherwise preserve.",
    "An outer JOIN fills missing values with NULL when there is no match. The highlighted condition can exclude those rows.",
    "Unmatched rows can disappear from the result if the filter rejects their NULL values.",
    "Compare unmatched rows before and after the filter. Check whether the condition belongs in WHERE or in the JOIN condition for your intent."],
  window_order_ties: ["Window Order Ties", "Rows with tied ordering values can receive different row numbers.",
    "ROW_NUMBER() assigns a number within each partition. When records tie on all ORDER BY values, their relative row numbers can change between executions.",
    "If later logic keeps only row number 1, it could pick a different record when the ordering values are tied.",
    "Check for repeated combinations of PARTITION BY and ORDER BY values. Compare the tied records and, where needed, choose a stable tie-breaker that reflects the business intent.",
    "Two records have the same parcel ID, scan timestamp and scan ID, but different statuses. Either could receive row number 1."],
  division_zero: ["Division by Zero", "The denominator may be zero for this division.",
    "The division has a zero denominator or a denominator that the static check could not establish as nonzero.",
    "A zero denominator can make the calculation fail or change its result, depending on the expression and execution settings.",
    "Check which inputs produce zero and verify the intended zero-handling behavior in your target environment."],
  null_comparison: ["NULL Comparison", "An ordinary comparison with NULL evaluates to UNKNOWN.",
    "Comparing a value with a NULL literal using an ordinary equality or inequality operator yields UNKNOWN.",
    "In a WHERE filter, only TRUE keeps the row. A comparison that yields UNKNOWN does not keep it.",
    "Check whether the intent is to test for missing values with IS NULL or IS NOT NULL."],
  not_in_null: ["NOT IN with NULL", "A NULL in the exclusion list can change which rows pass.",
    "When a value has no match in a NOT IN list containing NULL, SQL can return UNKNOWN for the condition.",
    "Rows that appear eligible can be excluded if the NOT IN condition yields UNKNOWN.",
    "Check whether the list or subquery can contain NULL. Compare a matching row and a nonmatching row against the intended exclusion logic."],
  select_star: ["SELECT Star", "The output columns depend on the input schema.",
    "A star projection takes columns from the input rather than naming each output column.",
    "Schema changes can alter the output that downstream queries receive.",
    "Compare the actual output schema with the intended column list and check the needs of downstream consumers."],
  declared_grain: ["Declared Grain", "The query structure may differ from the stated output grain.",
    "The declared grain describes which columns should identify one output row. This check compares it with the query structure.",
    "A difference can mean the query groups records at a different level from the one the analyst intended.",
    "Compare the grouping and output columns with the declared key. Use data to check actual uniqueness."],
  temporal_join: ["Temporal JOIN", "Date-range JOIN conditions may match more than one record.",
    "The JOIN compares a date or timestamp with a validity interval. Overlapping intervals for the same key can both match.",
    "A row could match multiple records and contribute more than once to later results.",
    "Check for overlapping intervals on the JOIN key and verify boundary behavior against the intended effective-date rules."],
  set_operation: ["Set Operation", "Output columns are matched by position in the set operation.",
    "The set operation compares or combines the outputs of its branches. What SQL retains depends on the operator and whether it uses ALL.",
    "Column order, compatible data types and duplicate handling affect the resulting rows.",
    "Compare output positions and types across branches. Verify the expected duplicate behavior with representative data."],
};

export const classifications = {
  structural_fact: ["Structural Fact", "The SQL structure or expression has an established property. Business impact still depends on how the query is used."],
  conditional_risk: ["Conditional Risk", "The pattern can cause a problem under the reported conditions. Confirm whether those conditions apply."],
  data_dependent: ["Data-Dependent Finding", "Static analysis cannot establish that the triggering records exist. Verify the pattern with data."],
  schema_dependent: ["Schema-Dependent Finding", "The conclusion depends on catalog or schema information that static analysis has not verified."],
  business_dependent: ["Business-Dependent Finding", "The intended business rules determine whether the pattern needs changing."],
};

export const gapText = {
  unknown_schema: "Catalog metadata is unavailable, so TraceSQL cannot verify which columns the source contains.",
  unbound_value: "A runtime parameter has no supplied value during static analysis.",
  relation_template: "The actual source relation depends on unresolved runtime substitutions.",
  identifier_parameter: "A runtime identifier determines which source relation is used.",
  unresolved_source_column: "TraceSQL could not link this column to a resolved source.",
  uncertain_projection: "TraceSQL could not establish the complete list of output columns for this input.",
  unmodeled_statement_boundary: "TraceSQL could not establish a supported query structure or statement boundary.",
  unknown_qualifier: "TraceSQL could not match the column qualifier to an input in scope.",
  unknown_projected_column: "The referenced column was not found in the known projection.",
  unsupported_join: "This JOIN form is outside the supported static binding checks.",
  unsupported_statement: "This statement type is outside the supported static checks.",
  unsupported_template: "The runtime substitution prevents TraceSQL from checking this SQL structure.",
  parse_error: "The Databricks parser could not read this statement.",
  token_error: "TraceSQL could not determine statement boundaries from the input.",
  grain_requires_single_statement: "Expected output grain is supported only for single-statement queries. Remove the expected output grain or analyze one statement at a time.",
  invalid_expected_grain: "Enter distinct output column names separated by commas, or leave expected output grain blank.",
  input_byte_limit: "Shorten the SQL to fit the 32 KiB input limit.",
};

export function technicalTitle(value) {
  return String(value ?? "").split("_").filter(Boolean).map(word => word[0].toUpperCase() + word.slice(1)).join(" ");
}

export function findingTitle(id) {
  return Object.hasOwn(rules, id) ? rules[id][0] : technicalTitle(id) || "SQL Finding";
}

export function presentation(finding) {
  if (Object.hasOwn(rules, finding.rule_id)) return rules[finding.rule_id];
  return [findingTitle(finding.rule_id), finding.consequence, finding.fragment?.sql ? "TraceSQL flagged the SQL fragment shown below." : "Review the reported evidence for this finding.",
    finding.consequence, finding.verification];
}

export const glossary = {
  "Scope": "An individual query context such as a main query, CTE or nested query.",
  "CTE": "A named Common Table Expression defined with WITH and referenced within the statement.",
  "Source relation candidate": "A relation named in the SQL. Its existence and schema have not been verified.",
  "Catalog unverified": "TraceSQL did not check the relation or its columns against a live database catalog.",
  "Expected output grain": "The columns intended to identify one output row. Actual uniqueness requires data.",
  "Coverage": "What TraceSQL could and could not check.",
  "Provenance": "How the report was generated, including report and analyzer versions.",
  "Structural fact": classifications.structural_fact[1],
  "Conditional risk": classifications.conditional_risk[1],
  "Data-dependent finding": classifications.data_dependent[1],
  "Severity": "How significant the finding could be under its reported conditions.",
  "Confidence": "How strongly the available evidence supports the finding.",
  "Verified source range": "The reported SQL excerpt matched the editor at the original source location.",
  "Scope fallback": "The finding has no exact range. TraceSQL may select a verified representative expression in its scope.",
  "Completed": "Supported static checks completed. Overall SQL correctness still requires verification.",
  "Incomplete": "Some supported checks could only be performed in part.",
  "Unsupported": "No supported query region could be assessed.",
};

export const help = {
  "SQL Structure": "Search or expand query groups and select a scope or source to inspect its evidence. Source relation candidates are catalog unverified.",
  "SQL Editor": "Enter SQL, find text, or load an example. Analyze SQL to run static checks. Use expected output grain to declare the intended row key.",
  "Dependency Explorer": "Select a node or a table entry to inspect its evidence. Source Table means a discovered relation candidate, which could be a table or view. TraceSQL does not verify it against a catalog. Arrows point from a query to the input it uses. The graph describes SQL dependencies and cannot establish execution order or complete column lineage.",
  "Analysis Findings": "Select a card to inspect its evidence. Use filters to focus on particular findings. Static findings describe expression facts and potential risks.",
  "Finding Details": "Read what the pattern means, how it might affect the result and how to verify it. Technical Details retains the original report evidence and navigation precision.",
};
