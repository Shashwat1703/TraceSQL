import { el, words } from "./static-report.js";
import { appendParts, amount, cell, count, deltaText, evidenceTable, facts, heading, hint, partial, signed } from "./debugger-result-components.js";

function coverageState(value) {
  return { complete: "Complete", partial: "Partial", not_assessed: "Not assessed",
    not_applicable: "Not applicable", unsupported: "Unavailable for this profile" }[value] ?? words(value);
}

const combo = values => values?.map(cell).join(" · ") ?? "Unavailable";

export function keyEvidence(keys) {
  const content = el("div", undefined, "result-stack");
  if (!keys) {
    content.append(hint("Business-key attribution is unavailable for this checkpoint."));
    return content;
  }
  appendParts(content, facts([
    ["Business key", keys.column], ["Distinct non-NULL keys", count(keys.distinct_non_null)],
    ["NULL-key rows", count(keys.null_rows)], ["Repeated non-NULL keys", count(keys.repeated_non_null)],
    ["Added key occurrences", count(keys.added_occurrences)], ["Removed key occurrences", count(keys.removed_occurrences)],
    ["Eliminated non-NULL keys", count(keys.eliminated_non_null)],
  ].filter(([, value]) => value !== "Unavailable")),
  partial(keys.omitted, "key buckets"));
  const rows = (keys.null_bucket ? [...keys.observations, keys.null_bucket] : keys.observations)
    .map(row => [cell(row.key), count(row.before), count(row.after), signed(row.delta)]);
  if (rows.length) content.append(evidenceTable("Business-key multiplicity",
    ["Key", "Before", "After", "Change"], rows, 10));
  else content.append(hint(keys.omitted ? "The detail budget excluded the key rows." : "No key buckets were reported for this population."));
  return content;
}

export function joinEvidence(matches) {
  const content = el("div", undefined, "result-stack");
  const incoming = matches.distribution.reduce((total, [, rows]) => total + rows, 0);
  const unmatched = matches.distribution.find(([partners]) => partners === 0)?.[1] ?? 0;
  const multiple = matches.distribution.reduce((total, [partners, rows]) => total + (partners > 1 ? rows : 0), 0);
  const additional = matches.distribution.reduce((total, [partners, rows]) => total + Math.max(0, partners - 1) * rows, 0);
  content.append(facts([
    ["Right input", matches.rightLabel ?? matches.right_relation ?? matches.right_input], ["Right input rows", count(matches.rightRows)],
    ["Unmatched incoming rows", count(unmatched)], ["Incoming rows with multiple partners", count(multiple)],
    ["Extra rows from multiple matches", count(additional)],
    ["Right NULL join rows", count(matches.right_null_join_rows)],
    ...(matches.left_null_join_rows == null ? [] : [["Left NULL join rows", count(matches.left_null_join_rows)]]),
  ]));
  const bars = el("div", undefined, "result-distribution");
  for (const [partners, rows] of matches.distribution) {
    const line = el("div", undefined, "result-distribution-line");
    const track = el("div", undefined, "result-distribution-track");
    const fill = el("span");
    fill.dataset.tone = partners > 1 ? "increase" : partners === 0 ? "reference" : "verified";
    fill.style.width = `${incoming ? rows / incoming * 100 : 0}%`;
    track.append(fill);
    line.append(el("span", `${partners} ${partners === 1 ? "partner" : "partners"}`), track, el("strong", count(rows)));
    bars.append(line);
  }
  content.append(heading("JOIN Match Distribution"));
  if (matches.distribution.length) content.append(bars);
  else content.append(hint("The verified incoming population is empty."));
  if (matches.kind === "left") content.append(hint("LEFT JOIN preserves unmatched incoming rows using NULL right-side fields."));
  if (matches.by_key == null) content.append(hint("Per-key partner evidence is unavailable for this checkpoint."));
  else if (matches.by_key.length) content.append(evidenceTable("JOIN partners by business key",
    ["Key", "Partner matches", "Unmatched rows"],
    matches.by_key.map(key => [cell(key.key), count(key.partner_matches), count(key.unmatched_input_rows)]), 10));
  else content.append(hint(matches.omitted ? "The detail budget excluded the per-key partner rows." : "No per-key partner rows were reported."));
  appendParts(content, partial(matches.omitted, "JOIN key details"));
  return content;
}

export function predicateEvidence(predicate) {
  return facts([
    ["TRUE · retained", count(predicate.true)], ["FALSE · removed", count(predicate.false)],
    ["UNKNOWN · removed", count(predicate.unknown)],
  ]);
}

function baselineContent(model) {
  const { baseline, baselineStatus, baselineRows } = model;
  const content = el("div", undefined, "result-stack");
  content.append(heading("Original Query Output", "h3"),
    facts([["Baseline verification", words(baselineStatus)], ["Output rows", count(baselineRows)]]));
  if (baseline) content.append(baseline.rows.length ? evidenceTable("Original query output",
    baseline.columns.map(column => `${column.name} · ${column.logical_type}`),
    baseline.rows.map(row => row.map(cell))) : hint("The original query returned zero rows."));
  else content.append(hint("Output rows are unavailable in this report's retained evidence."));
  return content;
}

function grainContent(grain) {
  const content = el("div", undefined, "result-stack");
  if (!grain) return hint("Grain validation is unavailable. It requires a generalized report with a declared output grain.");
  const omissions = new Map(grain.omissions ?? []);
  const counted = (list, name) => count(list.length + (omissions.get(name) ?? 0));
  content.append(heading("Grain Summary", "h3"), facts([
    ["Outcome", words(grain.outcome)], ["Declared grain", grain.columns.join(", ")],
    ["NULL grain policy", grain.null_policy === "equal" ? "Group NULLs for uniqueness" : "Flag NULL combinations"],
    ...(grain.missing_columns.length ? [["Missing output columns", grain.missing_columns.join(", ")]] : [
      ["Duplicate combinations", counted(grain.duplicates, "duplicates")],
      ["NULL combinations", counted(grain.null_combinations, "null_combinations")],
    ]),
    ["Additional GROUP BY dimensions", grain.additional_group_dimensions == null ?
      "Unavailable for this output shape" : grain.additional_group_dimensions.join(", ") || "None"],
    ["Declared columns absent from GROUP BY", grain.missing_group_dimensions == null ?
      "Unavailable for this output shape" : grain.missing_group_dimensions.join(", ") || "None"],
    ["Reference population", grain.reference?.population ?? "No reference evidence"],
    ...(grain.reference ? [["Reference rows supplied", count(grain.reference.supplied_rows)], ["Reference source", grain.reference.source_id]] : []),
  ]), hint("Grain validation checks uniqueness under the declared NULL policy. Findings apply to this output population."));
  for (const [id, title, values, occurrences] of [
    ["duplicates", "Duplicate combinations", grain.duplicates, true],
    ["null_combinations", "NULL combinations", grain.null_combinations, true],
    ["absent_from_output", "In reference, absent from output", grain.absent_from_output, false],
    ["absent_from_reference", "In output, absent from reference", grain.absent_from_reference, false],
    ["reference_rows", "Supplied reference combinations", grain.reference_rows, false],
  ]) {
    if (values == null) continue;
    if (values.length || omissions.has(id) || grain.reference && id.startsWith("absent")) {
      content.append(heading(title));
      if (values.length) content.append(evidenceTable(title,
        occurrences ? [...grain.columns, "Occurrences"] : grain.columns, values.map(value =>
          occurrences ? [...value[0].map(cell), count(value[1])] : value.map(cell))));
      else if (!omissions.has(id)) content.append(hint("No differences observed."));
      appendParts(content, partial(omissions.get(id), "combinations"));
    }
  }
  return content;
}

function contributionContent(model) {
  const reconciliation = model.native?.reconciliation;
  const content = el("div", undefined, "result-stack");
  if (reconciliation) {
    const comparator = reconciliation.comparator;
    content.append(heading("Comparator Reconciliation", "h3"), facts([
      ["Comparator", comparator.label], ["Source", comparator.source_id],
      ["Comparator type", comparator.kind === "supplied" ? "Supplied reference" : "Before-filter population"],
      ["Reference total", amount(reconciliation.comparator_total)], ["Observed total", amount(reconciliation.observed_total)],
      ["Net change", deltaText(reconciliation.net_change)], ["Known group change", deltaText(reconciliation.known_group_change)],
      ["Unknown group changes", count(reconciliation.unknown_group_changes)],
      ["Change outside known groups", deltaText(reconciliation.change_outside_known_groups)],
    ]));
    for (const [label, rows, dimensions] of [
      ["By Business Key", reconciliation.by_key, ["Business key"]],
      ["By Output Group", reconciliation.by_group, ["Output group"]],
      ["By Business Key and Group", reconciliation.by_key_and_group, ["Business key", "Output group"]],
    ]) {
      if (!rows.length) continue;
      const byKey = label !== "By Output Group";
      const byGroup = label !== "By Business Key";
      content.append(heading(label), evidenceTable(label, [...dimensions, "Reference", "Observed", "Change"],
        rows.map(row => [...(byKey ? [cell(row.key)] : []), ...(byGroup ? [combo(row.group)] : []),
          amount(row.comparator), amount(row.observed), deltaText(row.delta)])));
    }
    return content;
  }
  if (!model.report.contributions?.length) return hint("Contribution evidence is unavailable for this report.");
  for (const section of model.report.contributions) {
    const label = model.scopes.get(section.scope_id)?.name ?? "Final query";
    const dims = section.group_columns.map(column => column.name);
    content.append(heading(`${label} · Retained Contributions`, "h3"),
      hint(`Coverage ${words(section.coverage)} · ${section.measure.name} (${section.measure.logical_type})`));
    appendParts(content, partial(section.omitted_groups, "group details"),
      section.by_group.length ? evidenceTable(`${label} contributions by output group`,
        [...dims, section.measure.name], section.by_group.map(row => [...row.group.map(cell), amount(row.amount)])) :
        hint(section.omitted_groups ? "The detail budget excluded all group rows." : "No retained group contributions."));
    appendParts(content, partial(section.omitted_key_groups, "key–group details"),
      section.by_key_and_group?.length ? evidenceTable(`${label} contributions by business key and group`,
        ["Key", ...dims, section.measure.name],
        section.by_key_and_group.map(row => [cell(row.key), ...row.group.map(cell), amount(row.amount)])) :
        hint(section.by_key_and_group == null ? "Per-key retained contributions are unavailable." :
          section.omitted_key_groups ? "The detail budget excluded all key–group rows." : "No retained key–group contributions."));
  }
  return content;
}

function coverageContent(model, raw) {
  const { report, snapshot } = model;
  const content = el("div", undefined, "result-stack");
  content.append(heading("Coverage", "h3"),
    facts(Object.entries(report.coverage).map(([label, state]) => [words(label), coverageState(state)])));
  if (report.gaps.length) {
    const gaps = el("ul");
    for (const gap of report.gaps) {
      const row = el("li");
      row.append(el("code", gap.code), document.createTextNode(gap.detail ? ` · ${gap.detail}` : ""));
      gaps.append(row);
    }
    content.append(heading("Reported Gaps"), gaps);
  }
  content.append(heading("Provenance", "h3"), facts([
    ["Report schema", report.schema_version], ["Execution engine", report.execution_engine ?
      `${report.execution_engine.name} ${report.execution_engine.version}` : "Unavailable"],
    ["Snapshot", snapshot?.id], ["Population", snapshot?.population],
    ["Declared completeness", snapshot?.completeness ? words(snapshot.completeness) : "Unavailable"],
    ["Snapshot SHA-256", report.snapshot_sha256 ?? snapshot?.sha256],
    ["SQL SHA-256", report.provenance.input_sha256], ["Engine profile", report.provenance.profile],
  ]));
  if (report.ingestion?.files?.length) content.append(heading("CSV Provenance"),
    evidenceTable("CSV provenance", ["Relation", "Rows", "Bytes", "SHA-256"], report.ingestion.files.map(file =>
      [file.relation, count(file.rows), count(file.file_bytes), file.file_sha256])));
  if (report.limitations?.length) {
    const notes = el("ul");
    notes.append(...report.limitations.map(note => el("li", note)));
    content.append(heading("Limitations"), notes);
  }
  const json = el("details");
  json.append(el("summary", "Report JSON"), el("pre", raw, "raw-report"));
  content.append(json);
  return content;
}

function nativeKeyContent(native) {
  const content = el("div", undefined, "result-stack");
  const matches = new Map((native.join_matches?.by_key ?? []).map(row => [row.key, row]));
  const changes = new Map((native.reconciliation?.by_key ?? []).map(row => [row.key, row]));
  const searchLabel = el("label", "Filter business keys");
  const search = el("input", undefined, "field");
  search.type = "search";
  searchLabel.append(search);
  const categoryLabel = el("label", "Key observations");
  const category = el("select");
  category.append(new Option("All keys", ""), new Option("Changed row multiplicity", "changed"),
    new Option("Eliminated", "eliminated"));
  if (native.join_matches) category.append(new Option("Unmatched at JOIN", "unmatched"));
  categoryLabel.append(category);
  const controls = el("div", undefined, "result-key-controls");
  controls.append(searchLabel, categoryLabel);
  const output = el("div");
  function draw() {
    const query = search.value.trim().toLowerCase();
    const visible = native.key_flow.filter(row => cell(row.key).toLowerCase().includes(query) &&
      (category.value === "" || category.value === "changed" && row.input_rows !== row.output_rows ||
        category.value === "eliminated" && Boolean(row.eliminated_at) ||
        category.value === "unmatched" && matches.get(row.key)?.unmatched_input_rows > 0));
    output.replaceChildren(visible.length ? evidenceTable("Native key flow",
      ["Key", "Input", "Before WHERE", "Retained", "Partner matches", "Unmatched rows", "Eliminated at", "Contribution change"],
      visible.map(row => [cell(row.key), count(row.input_rows), count(row.before_filter_rows), count(row.output_rows),
        count(matches.get(row.key)?.partner_matches), count(matches.get(row.key)?.unmatched_input_rows),
        row.eliminated_at ? words(row.eliminated_at) : row.output_rows ? "Retained" : "Stage unavailable",
        deltaText(changes.get(row.key)?.delta)])) : hint("No reported keys match your filters."));
  }
  search.oninput = draw;
  category.onchange = draw;
  draw();
  content.append(heading("Affected Business Keys", "h3"), controls, output, hint(words(native.attribution)));
  return content;
}

export function evidenceContent(tab, model, raw, stage, original, setGenerated) {
  const content = el("div", undefined, "result-stack");
  if (tab === "baseline") return baselineContent(model);
  if (tab === "grain") return grainContent(model.report.grain);
  if (tab === "contributions") return contributionContent(model);
  if (tab === "coverage") return coverageContent(model, raw);
  if (tab === "keys") {
    if (model.native?.key_flow) return nativeKeyContent(model.native);
    content.append(heading(stage ? `${stage.scope} · ${stage.operation}` : "Business-key evidence", "h3"), keyEvidence(stage?.keys));
    if (model.report.source_key_population) content.append(heading("Registered Source Key Population"), keyEvidence(model.report.source_key_population));
    return content;
  }
  if (tab === "predicates") {
    const stages = model.rows.filter(item => item.predicate);
    if (!stages.length) return hint("No WHERE predicate outcomes are available in this report.");
    for (const item of stages) content.append(heading(`${item.scope} · ${item.operation}`), predicateEvidence(item.predicate));
    return content;
  }
  const choices = [
    ...(original == null ? [] : [{ id: "", sql: original }]),
    ...model.queries,
  ];
  if (!choices.length) return hint("No SQL evidence is available in this report.");
  const label = el("label", "SQL evidence");
  const select = el("select");
  select.append(...choices.map(query => new Option(query.id || "Original SQL", query.id)));
  label.append(select);
  const pre = el("pre", undefined, "result-sql");
  pre.tabIndex = 0;
  pre.setAttribute("aria-label", "Selected SQL text");
  const copy = el("button", "Copy SQL Evidence", "button");
  const copied = el("span");
  copied.setAttribute("role", "status");
  function show(id) {
    const selected = choices.find(query => query.id === id) ?? choices[0];
    select.value = selected.id;
    pre.textContent = selected.sql;
    copied.textContent = "";
  }
  setGenerated(show);
  select.onchange = () => show(select.value);
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(pre.textContent); copied.textContent = "SQL copied."; }
    catch { copied.textContent = "Clipboard unavailable. Select the SQL to copy it."; }
  };
  show(stage?.id);
  content.append(label, copy, copied, pre);
  return content;
}
