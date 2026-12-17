import { classifications, findingTitle, gapText, presentation, technicalTitle } from "./static-language.js";
import { diagnosticKind, diagnosticLabels } from "./sql-diagnostics.js";

function findingScope(item) {
  return item?.data?.kind === "cte" ? `CTE: ${item.label}` : item?.label;
}

export function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

export function words(value) {
  const text = String(value ?? "").replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const scopeNames = { root: "Root query", cte: "CTE", derived_table: "Derived table",
  subquery: "Nested SELECT", set_operation: "Set branch", union: "Set branch" };
const coverageNames = { no_finding: "Evaluated · no finding", not_applicable: "Not applicable",
  unsupported: "Unsupported", blocked: "Blocked", partial: "Partial assessment" };

function scopeLabel(scope) {
  const part = scope.id.split("/").at(-1);
  const name = part.match(/\[(.*)\]/)?.[1];
  if (name && ["cte", "derived_table"].includes(scope.kind)) {
    try { return decodeURIComponent(name); } catch { return name; }
  }
  const description = scopeNames[scope.kind] ?? words(scope.kind);
  return name ? `${description} ${name}` : description;
}

export function staticModel(report) {
  const items = new Map();
  const scopes = report.statements.flatMap(statement => statement.scopes);
  const edges = report.statements.flatMap(statement => statement.dependencies);
  const gaps = [...report.gaps, ...report.statements.flatMap(statement => statement.gaps),
    ...scopes.flatMap(scope => scope.gaps)];
  const gapsById = new Map(gaps.filter(gap => gap.id).map(gap => [gap.id, gap]));
  for (const [index, statement] of report.statements.entries()) {
    const kind = statement.gaps.map(diagnosticKind).find(Boolean);
    items.set(statement.id, { id: statement.id, type: "statement", label: `Statement ${index + 1}`,
      description: kind ? `${diagnosticLabels[kind]} · Unassessed` : words(statement.status), data: statement, statement });
    for (const scope of statement.scopes) {
      items.set(scope.id, { id: scope.id, type: scope.kind, label: scope.kind === "root" ? `Root query · Statement ${index + 1}` : scopeLabel(scope),
        description: scopeNames[scope.kind] ?? words(scope.kind), data: scope, statement });
    }
  }
  for (const relation of report.source_relations) {
    items.set(relation.id, { id: relation.id, type: "relation", label: relation.name,
      description: "Catalog candidate", data: relation });
  }
  for (const id of new Set(edges.flatMap(edge => [edge.source_id, edge.target_id]))) {
    if (items.has(id)) continue;
    const gap = gapsById.get(id);
    items.set(id, { id, type: "unresolved", label: gap?.fragment?.sql || "Unresolved input",
      description: "Unresolved input", data: gap });
  }
  for (const edge of edges.filter(edge => edge.kind === "unresolved_input")) {
    const item = items.get(edge.target_id);
    if (item.type === "relation" || item.type === "statement") continue;
    item.description = "Unresolved input";
    item.unresolved = true;
  }
  const findings = new Map(report.findings.map(item => [item.id, item]));
  const graphItems = [...items.values()].filter(item => item.type !== "statement");
  return { report, items, findings, edges, gaps, graphItems, scopes };
}

function group(title, items, open = true) {
  const details = el("details", undefined, "explorer-group");
  details.open = open;
  details.append(el("summary", title), ...items);
  return details;
}

export function option(item, caption = "") {
  const button = el("button", item.label, "select-row live-select");
  button.type = "button";
  button.dataset.pick = item.id;
  button.title = item.id;
  button.setAttribute("aria-pressed", "false");
  if (caption) button.append(el("small", caption));
  return button;
}

export function showStructure(container, model, search) {
  const query = search.trim().toLowerCase();
  const children = new Map();
  for (const scope of model.scopes) {
    const item = model.items.get(scope.id);
    const parent = scope.parent_id || item.statement.id;
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(item);
  }
  const matches = item => `${item.label} ${item.id} ${item.description}`.toLowerCase().includes(query);
  function branch(item, include = false) {
    const match = matches(item);
    const nested = (children.get(item.id) ?? []).map(child => branch(child, include || match)).filter(Boolean);
    if (!include && !match && !nested.length) return null;
    const button = option(item, item.label === item.description ? "" : item.description);
    if (!nested.length) return button;
    const subtree = group(item.label, nested);
    const summary = subtree.querySelector("summary");
    summary.textContent = "";
    summary.append(button);
    return subtree;
  }
  const statements = model.report.statements.map(stmt => branch(model.items.get(stmt.id))).filter(Boolean);
  const catalog = model.graphItems.filter(item => item.type === "relation" && matches(item));
  const unresolved = model.graphItems.filter(item => (item.unresolved || item.type === "unresolved") && matches(item));
  const sections = [];
  if (statements.length) sections.push(group("Statements", statements));
  if (catalog.length) sections.push(group("Source relation candidates", catalog.map(item => option(item, "Catalog unverified"))));
  if (unresolved.length) sections.push(group("Unresolved inputs", unresolved.map(item => option(item))));
  container.replaceChildren(...(sections.length ? sections : [el("p", "No matching structure.", "live-placeholder")]));
}

export function miniTable(headers, rows) {
  const table = el("table");
  const heading = table.createTHead().insertRow();
  for (const name of headers) {
    const th = el("th", name);
    th.scope = "col";
    heading.append(th);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) {
      const cell = tr.insertCell();
      if (value instanceof Node) cell.append(value); else cell.textContent = value;
    }
  }
  return table;
}

function statusTable(values) {
  return miniTable(["Check", "State"], Object.entries(values ?? {}).map(([name, value]) =>
    [words(name), coverageNames[value] || words(value)]));
}

export function showCoverage(container, model) {
  const { report, gaps, items } = model;
  const groups = new Map();
  for (const gap of [...new Map(gaps.map(gap => [JSON.stringify(gap), gap])).values()]) {
    if (!groups.has(gap.code)) groups.set(gap.code, []);
    const entry = el("p");
    if (gap.detail) entry.append(el("span", gap.detail + " "));
    if (gap.fragment?.sql) entry.append(el("code", gap.fragment.sql));
    groups.get(gap.code).push(entry);
  }
  container.replaceChildren(el("h3", "Coverage gaps"));
  for (const [code, entries] of groups) {
    const explanation = gapText[code] || "This condition limits a supported static assessment.";
    container.append(group(explanation, [el("code", code), ...entries.filter(entry => entry.textContent)], false));
  }
  if (!groups.size) container.append(el("p", "No coverage gaps were reported."));
  container.append(el("h3", "Report coverage"), statusTable(report.coverage));
  for (const statement of report.statements) {
    const pieces = [statusTable(statement.coverage)];
    for (const input of statement.templates ?? []) {
      const row = el("p", `${words(input.kind)} · ${words(input.transformation)} `);
      row.append(el("code", input.fragment.sql));
      pieces.push(row);
    }
    for (const scope of statement.scopes) {
      const data = [statusTable(scope.rule_states)];
      for (const gap of scope.gaps) data.push(el("p", `${gap.code}${gap.detail ? " · " + gap.detail : ""}`));
      if (scope.dependency_gap_scope_ids.length) {
        data.push(el("p", "Coverage depends on " + scope.dependency_gap_scope_ids.join(", ")));
      }
      pieces.push(group(`${items.get(scope.id).label} · ${scope.id}`, data, false));
    }
    container.append(group(`${items.get(statement.id).label} · ${words(statement.status)}`, pieces, false));
  }
}

function section(container, title, values) {
  const entries = (Array.isArray(values) ? values : [values]).filter(Boolean);
  if (!entries.length) return;
  container.append(el("h4", title));
  for (const value of entries) container.append(el("p", value));
}

export function findingCard(finding, model) {
  const card = el("article", undefined, "finding live-finding");
  card.dataset.evidenceClass = finding.evidence;
  card.dataset.findingId = finding.id;
  const title = option({ id: finding.id, label: findingTitle(finding.rule_id) });
  const meta = el("div", undefined, "finding-meta");
  meta.append(el("span", technicalTitle(finding.severity), "kind"), el("span", classifications[finding.evidence]?.[0] || technicalTitle(finding.evidence), "kind"),
    el("span", findingScope(model.items.get(finding.scope_id))));
  card.append(title, meta, el("p", presentation(finding)[1]));
  return card;
}

export function showSelected(container, model, selected, note) {
  const finding = model?.findings.get(selected);
  const item = model?.items.get(finding?.scope_id || selected);
  if (!item && !finding) {
    container.replaceChildren(el("p", "Select a scope, source, or finding.", "live-placeholder"));
    return;
  }
  const content = el("div", undefined, "panel-content selection-detail");
  content.append(el("h3", finding ? findingTitle(finding.rule_id) : item.label));
  if (finding) {
    const [, , meaning, impact, verify, example] = presentation(finding);
    const classification = classifications[finding.evidence];
    content.append(el("p", [technicalTitle(finding.severity), classification?.[0] || technicalTitle(finding.evidence), findingScope(item)].filter(Boolean).join(" · ")));
    section(content, "What does this mean?", meaning);
    section(content, "Where is the potential problem?", note);
    content.append(sqlFragment(finding.fragment.sql));
    section(content, "Why does it matter?", impact);
    if (example) section(content, "Consider this example · Synthetic illustration", example);
    section(content, "How can you verify this?", verify);
    section(content, "Is this a confirmed problem?", classification?.[1] || "Review the report evidence and stated limits before drawing a conclusion.");
    section(content, "Conditions and limits", [...finding.assumptions, ...finding.limitations]);
    const technical = el("div", undefined, "technical-details");
    section(technical, "Rule, scope and confidence", [finding.rule_id, item?.id, technicalTitle(finding.confidence)]);
    section(technical, "Severity and evidence category", [finding.severity, finding.evidence]);
    section(technical, "Original consequence", finding.consequence);
    section(technical, "Original verification guidance", finding.verification);
    section(technical, "Original assumptions", finding.assumptions);
    section(technical, "Original limitations", finding.limitations);
    section(technical, "Source-navigation precision", finding.navigation?.precision || finding.fragment.precision);
    for (const fragment of finding.related_fragments) technical.append(sqlFragment(fragment.sql));
    content.append(group("Technical Details", [technical], false));
  } else {
    content.append(el("code", item.id, "fragment"));
    section(content, "Source or scope type", item.description);
    if (item.data?.fragment?.sql) content.append(el("code", item.data.fragment.sql, "fragment"));
    section(content, "Coverage gaps", item.data?.gaps?.map(gap => `${gap.code} ${gap.detail || ""}`));
    section(content, "Coverage depends on", item.data?.dependency_gap_scope_ids);
    if (item.data?.rule_states) content.append(statusTable(item.data.rule_states));
    if (item.type === "relation") section(content, "Catalog verification", "Name observed in SQL. Catalog and columns are unverified.");
  }
  container.replaceChildren(content);
}


function sqlFragment(sql) {
  const pre = el("pre", undefined, "finding-sql");
  const code = el("code");
  const pattern = /'(?:(?:'')|[^'])*'|`[^`]*`|\b(?:SELECT|FROM|WHERE|JOIN|LEFT|RIGHT|FULL|INNER|OUTER|ON|OVER|PARTITION|BY|ORDER|AS|NULL|NOT|IN|IS|AND|OR|CASE|WHEN|THEN|ELSE|END|SUM|ROW_NUMBER|DESC|ASC)\b/gi;
  let end = 0;
  for (const match of sql.matchAll(pattern)) {
    code.append(sql.slice(end, match.index), el("span", match[0], match[0].startsWith("'") ? "sql-string" : "sql-keyword"));
    end = match.index + match[0].length;
  }
  code.append(sql.slice(end));
  pre.append(code);
  return pre;
}
