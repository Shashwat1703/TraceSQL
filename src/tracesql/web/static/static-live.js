import { EditorState, EditorView, HighlightStyle, MySQL, defaultKeymap, drawSelection,
  highlightActiveLine, history, historyKeymap, keymap, lineNumbers, openSearchPanel, searchKeymap,
  sql, syntaxHighlighting, tags } from "./vendor/workbench.js";
import { createSelection, sourceRange } from "./selection.js";
import { dependencyGraph } from "./dependency-graph.js";
import { el, findingCard, miniTable, option, showCoverage, showSelected, showStructure,
  staticModel, words } from "./static-report.js";
import { diagnosticLabels, diagnosticRange, matchesSource, reportDiagnostics,
  setSqlDiagnostics, sqlDiagnostics } from "./sql-diagnostics.js";

import { classifications, findingTitle, gapText, glossary, help, technicalTitle } from "./static-language.js";
import { workbenchLayout } from "./workbench-layout.js";
import { editorSearch } from "./editor-search.js";

const workbench = document.querySelector("[data-live]");
const find = selector => workbench.querySelector(selector);
const grain = find("#expected-grain");
const example = find("#live-example");
const analyze = find("[data-analyze]");
const exportButton = find("[data-export]");
const location = find("[data-location]");
const table = find("[data-edges]");
const scopeSearch = find("#scope-search");
const findings = find("[data-findings]");
const filters = [...workbench.querySelectorAll("[data-filter]")];
const selection = createSelection(workbench);
const graph = dependencyGraph(find("[data-graph]"), item => pick(item.id));
let model = null;
let raw = null;
let submittedRevision = -1;
let revision = 0;
let active = null;
let lastError = null;
let exampleRequest = 0;
let showHistory = false;
let wasStale = false;
let staleTimer;
let applied = {};
const layout = workbenchLayout(workbench, {
  structure: "SQL Structure", editor: "SQL Editor", dependencies: "Dependency Explorer",
  findings: "Analysis Findings", details: "Finding Details",
}, () => {
  if (!model) return;
  graph.render(model.graphItems, model.edges, layout.orientation);
  graph.select(selection.current?.scopeId);
});

const highlighting = HighlightStyle.define([
  { tag: tags.keyword, class: "sql-keyword" },
  { tag: [tags.string, tags.special(tags.string)], class: "sql-string" },
  { tag: [tags.number, tags.bool, tags.null], class: "sql-number" },
  { tag: tags.comment, class: "sql-comment" },
  { tag: [tags.operator, tags.punctuation], class: "sql-operator" },
]);
const extensions = [
    EditorView.cspNonce.of(workbench.dataset.editorNonce), lineNumbers(), drawSelection(),
    highlightActiveLine(), history(), editorSearch(), keymap.of([...searchKeymap, ...defaultKeymap, ...historyKeymap]),
    sql({ dialect: MySQL }), syntaxHighlighting(highlighting), sqlDiagnostics,
    EditorView.contentAttributes.of({ "aria-label": "Databricks SQL", spellcheck: "false" }),
    EditorView.updateListener.of(update => { if (update.docChanged) edited(); }),
    EditorView.domEventHandlers({ click: (event, view) => {
      if (view.state.selection.main.empty) selectAt(view.posAtCoords(event));
    } }),
    EditorState.allowMultipleSelections.of(false),
];
const editor = new EditorView({ parent: find("[data-editor]"), extensions });

const buffer = () => editor.state.doc.toString();
const stale = () => Boolean(model && submittedRevision !== revision);

function renderState() {
  const ready = Boolean(buffer().trim());
  const statuses = {
    completed: "Supported static checks completed. Databricks validity and execution still need verification.",
    incomplete: "Some checks could only be performed in part. Review the coverage gaps.",
    unsupported: "No static analysis could be completed. Check the report for parsing issues or unsupported constructs.",
    rejected: "This input was declined. Review the reason before retrying.",
    failed: "Analysis could not finish. You can run it again.",
  };
  let code = ready ? "ready" : "empty";
  let message = ready ? "Ready to analyze Databricks SQL." : "Enter SQL or load an example.";
  if (active) [code, message] = ["analyzing", stale() ? "Analyzing. Previous results are stale." : "Analyzing submitted SQL."];
  else if (lastError) [code, message] = [lastError.status, lastError.message + (stale() ? " Previous results are stale." : "")];
  else if (stale()) [code, message] = ["stale", "SQL or grain changed. Run a new analysis to view current results."];
  else if (model) {
    code = model.report.status;
    message = code === "rejected" ? gapText[model.report.gaps[0]?.code] || statuses.rejected : statuses[code];
  }
  const badge = find("[data-status]");
  badge.dataset.liveStatus = code;
  badge.textContent = { ready: "Ready to analyze", empty: "Empty workspace", stale: "Stale report" }[code] || words(code);
  find("[data-message]").textContent = message;
  const lines = editor.state.doc.lines - Number(buffer().endsWith("\n"));
  find("[data-lines]").textContent = `${lines} ${lines === 1 ? "line" : "lines"}`;
  analyze.disabled = !ready || Boolean(active);
  exportButton.disabled = raw === null || (stale() && !showHistory);
  find("[data-history-actions]").hidden = !stale();
  const count = find("[data-finding-count]");
  count.hidden = !model || (stale() && !showHistory);
  count.textContent = model ? `${stale() ? "Previous analysis · " : ""}${visibleFindings().length} of ${model.report.findings.length}` : "";
  find("[data-history]").textContent = showHistory ? "Hide Previous Results" : "View Previous Results";
  workbench.classList.toggle("history-hidden", stale() && !showHistory);
  workbench.classList.toggle("history-visible", stale() && showHistory);
  for (const panel of workbench.querySelectorAll("[data-panel]:not([data-panel=editor])")) {
    if (stale() && !showHistory) panel.setAttribute("inert", "");
    else panel.removeAttribute("inert");
  }
  for (const button of workbench.querySelectorAll("[data-diagnostic-jump]")) button.disabled = stale();
  for (const tab of workbench.querySelectorAll(".live-bottom [role=tabpanel]")) {
    tab.setAttribute("data-previous", stale() && showHistory ? "Previous Analysis" : "");
  }
  exportButton.textContent = stale() ? "Export stale JSON" : "Export JSON";
  workbench.classList.toggle("has-stale-report", stale());
}

function edited() {
  revision++;
  active = null;
  if (stale() && !wasStale) {
    showHistory = false;
    const notice = find("[data-stale-notice]");
    notice.textContent = "Previous analysis moved to history.";
    notice.hidden = false;
    clearTimeout(staleTimer);
    staleTimer = setTimeout(() => { notice.hidden = true; }, 3500);
  }
  wasStale = stale();
  lastError = null;
  location.textContent = stale() ? "Source navigation is disabled for the stale report." : "SQL edited";
  renderState();
  if (selection.current) renderSelection(false);
}

function setSource(text) {
  editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: text }, selection: { anchor: 0 } });
  editor.scrollDOM.scrollTo(0, 0);
}

example.addEventListener("change", async () => {
  if (!example.value) return;
  const order = ++exampleRequest;
  const started = revision;
  try {
    const response = await fetch(example.value);
    if (!response.ok) throw new Error("Example unavailable");
    const text = await response.text();
    if (order !== exampleRequest || revision !== started) return;
    showHistory = false;
    setSource(text);
    grain.value = "";
    edited();
    editor.focus();
  } catch {
    if (order !== exampleRequest || revision !== started) return;
    lastError = { status: "failed", message: "The registered example could not be loaded." };
    renderState();
  } finally {
    if (order === exampleRequest) example.value = "";
  }
});
grain.addEventListener("input", () => {
  editor.dispatch({ selection: { anchor: editor.state.selection.main.head }, effects: setSqlDiagnostics.of([]) });
  edited();
});
find("[data-clear]").addEventListener("click", () => {
  if (buffer() || grain.value || model || active) openDialog("clear-confirmation", find("[data-clear]"));
});
find("[data-confirm-clear]").addEventListener("click", clearWorkspace);
find("[data-history]").addEventListener("click", () => {
  showHistory = !showHistory;
  renderState();
});
function openFind() {
  layout.reveal("editor");
  openSearchPanel(editor);
}
find("[data-find]").addEventListener("click", openFind);
find("[data-copy]").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(buffer());
    location.textContent = "SQL copied.";
  } catch {
    location.textContent = "Clipboard unavailable. Select SQL and use your browser’s copy command.";
  }
});

analyze.addEventListener("click", async () => {
  if (active || !buffer().trim()) return;
  const request = { revision };
  const payload = { sql: buffer(), expected_grain: grain.value.trim() ? grain.value.split(",").map(name => name.trim()) : null };
  active = request;
  lastError = null;
  renderState();
  try {
    const response = await fetch("/api/static-xray/analyze", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    const serialized = await response.text();
    if (active !== request || request.revision !== revision) return;
    const report = JSON.parse(serialized);
    if (report.error) {
      lastError = { status: response.status < 500 ? "rejected" : "failed", message: report.error.message };
    } else if (response.ok && report.mode === "static" && report.schema_version === "1.0") {
      const diagnostics = reportDiagnostics(report);
      const verifiedSource = diagnostics.some(item => item.fragment) &&
        await matchesSource(payload.sql, report.provenance.input_sha256);
      if (active !== request || request.revision !== revision || payload.sql !== buffer()) return;
      const located = diagnostics.map(diagnostic => ({ diagnostic,
        range: verifiedSource ? diagnosticRange(payload.sql, diagnostic) : null }));
      model = staticModel(report);
      raw = serialized;
      submittedRevision = request.revision;
      wasStale = false;
      showHistory = false;
      find("[data-stale-notice]").hidden = true;
      clearTimeout(staleTimer);
      editor.dispatch({ effects: setSqlDiagnostics.of(located.filter(({ range }) =>
        range && range.precision !== "statement").map(({ diagnostic, range }) => ({ diagnostic, ...range }))) });
      renderReport(located);
    } else {
      throw new Error("Unexpected response");
    }
  } catch {
    if (active === request) lastError = { status: "failed", message: "Analysis could not be loaded. Try again." };
  } finally {
    if (active === request) {
      active = null;
      renderState();
    }
  }
});

exportButton.addEventListener("click", () => {
  if (exportButton.disabled) return;
  const url = URL.createObjectURL(new Blob([raw], { type: "application/json" }));
  const link = el("a");
  link.href = url;
  link.download = `tracesql-static-${stale() ? "stale-" : ""}${model.report.provenance.input_sha256?.slice(0, 12) || model.report.status}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function pick(id, navigate = true) {
  if (!model || (stale() && !showHistory) || (!model.items.has(id) && !model.findings.has(id))) return;
  const finding = model.findings.get(id);
  selection.set({ kind: finding ? "finding" : "structure", id, scopeId: finding?.scope_id || id, navigate });
}

function selectAt(position) {
  if (!model || stale() || position === null) return;
  const text = buffer();
  const offset = position - Number(text.startsWith("\uFEFF"));
  const candidates = [...model.findings.values(), ...model.scopes];
  for (const candidate of candidates) {
    const range = sourceRange(text, candidate.navigation);
    if (range && range.start <= offset && offset < range.end) {
      location.textContent = "Selected from verified SQL";
      pick(candidate.id, false);
      return;
    }
  }
}

function navigation(item, finding, jump = false) {
  if (stale()) return "Previous analysis · Source navigation disabled";
  if (!item) return "Source navigation unavailable";
  const sqlText = buffer();
  const exact = finding ? finding.navigation : item.data?.navigation ??
    (item.type === "statement" ? item.data.fragment : null);
  const scope = finding && item.data?.navigation;
  const fallback = item.statement?.fragment;
  for (const [fragment, note] of [[exact, item.type === "cte" && !finding ? "Verified representative CTE projection" : "Verified source range"], [scope, "Scope fallback · Verified representative projection"],
    [fallback, "Statement fallback · Verified statement excerpt"]]) {
    const range = sourceRange(sqlText, fragment);
    if (!range) continue;
    const bom = Number(sqlText.startsWith("\uFEFF"));
    const from = range.start + bom;
    const to = range.end + bom;
    if (jump) editor.dispatch({ selection: { anchor: from, head: to }, effects: EditorView.scrollIntoView(from, { y: "center" }) });
    return finding && fragment !== exact && finding.fragment.precision === "regenerated" ?
      `${note}. The finding fragment is regenerated and has no verified exact location.` : note;
  }
  return finding?.fragment.precision === "regenerated" ?
    "Regenerated fragment · No verified source location" : "No verified source range is available";
}

function reflectSelection() {
  const picked = selection.current;
  for (const button of workbench.querySelectorAll("[data-pick]")) {
    button.setAttribute("aria-pressed", String(button.dataset.pick === picked?.id));
    button.toggleAttribute("data-related", button.dataset.pick === picked?.scopeId);
  }
}

function renderSelection(navigate = true) {
  const picked = selection.current;
  const finding = model?.findings.get(picked?.id);
  const item = model?.items.get(picked?.scopeId);
  const note = picked ? navigation(item, finding, navigate) : "Select a finding or scope to inspect source evidence.";
  if (picked) location.textContent = note;
  reflectSelection();
  graph.select(item?.id);
  showSelected(find("[data-selected]"), model, picked?.id, note);
  if (find("#reading").open) renderReading(note);
}

workbench.addEventListener("tracesql:selectionchange", event => renderSelection(event.detail?.navigate !== false));
workbench.addEventListener("click", event => {
  const button = event.target.closest("[data-pick]");
  if (button) pick(button.dataset.pick);
});

function visibleFindings() {
  return model?.report.findings.filter(finding => Object.entries(applied).every(([key, value]) =>
    !value || finding[key] === value)) ?? [];
}
function renderFindings() {
  const visible = visibleFindings();
  const status = model?.report.status;
  const empty = status === "rejected" ? "Input rejected before findings could be produced." :
    status === "failed" ? "Analysis failed before findings could be produced." :
    status === "unsupported" ? "No supported query region could be assessed." :
    model?.report.findings.length ? "No findings match these filters." : "No findings from the supported checks.";
  findings.replaceChildren(...(visible.length ? visible.map(finding => findingCard(finding, model)) :
    [el("p", empty, "live-placeholder")]));
  find("[data-finding-count]").textContent = model ? `${stale() ? "Previous analysis · " : ""}${visible.length} of ${model.report.findings.length}` : "";
  const activeFilters = Object.entries(applied).filter(([, value]) => value).map(([key, value]) => filterLabel(key, value));
  const selected = selection.current?.id;
  const filtered = selected && model?.findings.has(selected) && !visible.some(item => item.id === selected);
  find("[data-active-filters]").textContent = [activeFilters.join(" · "), filtered ? "Selected finding is outside the filters." : ""].filter(Boolean).join(" · ");
  find("[data-clear-filters]").hidden = !activeFilters.length;
  reflectSelection();
}
function filterLabel(key, value) {
  if (key === "scope_id") return `${model?.items.get(value)?.label} · ${value}`;
  if (key === "rule_id") return findingTitle(value);
  if (key === "evidence") return classifications[value]?.[0] || technicalTitle(value);
  return technicalTitle(value);
}
find("[data-reset]").addEventListener("click", () => { for (const filter of filters) filter.value = ""; });
find("[data-apply-filters]").addEventListener("click", () => {
  applied = Object.fromEntries(filters.map(filter => [filter.dataset.filter, filter.value]));
  renderFindings();
  find("#filters").close();
});
find("[data-clear-filters]").addEventListener("click", () => { applied = {}; renderFindings(); });

scopeSearch.addEventListener("input", () => {
  if (model) {
    showStructure(find("[data-structure]"), model, scopeSearch.value);
    reflectSelection();
  }
});

function renderReport(diagnostics) {
  const { report, edges, items, gaps, scopes } = model;
  selection.set(null);
  location.textContent = "Select a finding or scope to navigate to verified SQL.";
  const ctes = scopes.filter(scope => scope.kind === "cte").length;
  const unresolved = new Set(edges.filter(edge => edge.kind === "unresolved_input").map(edge => edge.target_id)).size;
  const count = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;
  find("[data-counts]").textContent = [count(scopes.length, "Scope"), count(ctes, "CTE"),
    count(report.source_relations.length, "Source Candidate"), count(unresolved, "Unresolved Relation")].join(" · ");
  showStructure(find("[data-structure]"), model, scopeSearch.value);
  graph.render(model.graphItems, edges, layout.orientation);
  find("[data-graph]").dataset.emptyMessage = report.status === "unsupported" ?
    "Dependencies could not be established for this SQL." : "No dependencies were reported.";
  find("[data-edge-search]").value = "";
  renderEdges();
  showCoverage(find("[data-coverage]"), model);
  const provenance = [["Schema version", report.schema_version], ["Dialect", report.dialect],
    ["Parser", `${report.parser.name} ${report.parser.version}`], ["Analyzer", report.provenance.analyzer_version],
    ["Input SHA-256", report.provenance.input_sha256 || "Unavailable"], ["Normalization", report.provenance.normalization]];
  find("[data-provenance]").replaceChildren(miniTable(["Field", "Value"], provenance),
    ...report.limitations.map(limit => el("p", limit)));
  find("[data-json]").textContent = raw;

  const summary = find("[data-gap-summary]");
  const codes = [...new Set(gaps.map(gap => gap.code))];
  summary.replaceChildren();
  const parsing = diagnostics.filter(({ diagnostic }) => diagnostic.kind !== "unsupported_syntax");
  if (parsing.length) {
    const warning = el("div", undefined, "parse-warning");
    const affected = [...new Set(parsing.map(({ diagnostic }) => items.get(diagnostic.statementId)?.label).filter(Boolean))].join(", ");
    const assessed = report.statements.filter(statement => statement.scopes.length).length;
    warning.append(el("strong", affected ? `Parsing issue in ${affected}` : "Parsing issue in the submitted SQL"));
    if (report.statements.length) {
      warning.append(el("p", `${assessed} analyzed · ${report.statements.length - assessed} unassessed`));
    }
    warning.append(el("p", assessed ? "Findings from analyzed statements are still available." :
      "No static analysis could be completed. Review the parsing diagnostics."));
    summary.append(warning);
  }
  for (const { diagnostic, range } of diagnostics) {
    const card = el("div", undefined, "sql-diagnostic");
    card.dataset.diagnostic = diagnostic.kind;
    const statement = items.get(diagnostic.statementId)?.label;
    card.append(el("strong", [diagnosticLabels[diagnostic.kind], statement].filter(Boolean).join(" · ")));
    card.append(el("p", diagnostic.detail || (diagnostic.kind === "unsupported_syntax" ?
      "This construct is outside the supported static checks." : "The parser could not assess this SQL.")));
    if (diagnostic.guidance) card.append(el("p", diagnostic.guidance));
    if (range) {
      const { from, to, precision } = range;
      const label = { exact_token: "Go to token", insertion_boundary: "Go to insertion point", statement: "Go to statement" };
      const button = el("button", label[precision], "button");
      button.type = "button";
      button.dataset.diagnosticJump = "";
      button.addEventListener("click", () => {
        if (stale()) return;
        layout.reveal("editor");
        editor.dispatch({ selection: { anchor: from, head: to },
          effects: EditorView.scrollIntoView(from, { y: "center" }) });
        location.textContent = { exact_token: "Verified diagnostic token", insertion_boundary: "Verified insertion point",
          statement: "Statement location · No exact syntax-error position reported" }[precision];
        editor.focus();
      });
      card.append(button);
    }
    summary.append(card);
  }
  if (codes.length) {
    const text = gapText[codes.includes("relation_template") ? "relation_template" : codes[0]] ||
      gaps[0].detail || "Review the report’s coverage limits.";
    const button = el("button", "View coverage", "text-link coverage-link");
    button.addEventListener("click", () => {
      const tab = find("#live-evidence-tab-coverage");
      tab.click();
      tab.focus();
    });
    const details = el("details");
    details.open = !summary.childElementCount;
    details.append(el("summary", "Coverage gaps"), el("p", text), button);
    summary.append(details);
  }
  for (const filter of filters) {
    const key = filter.dataset.filter;
    const values = [...new Set(report.findings.map(finding => finding[key]))].sort();
    filter.replaceChildren(new Option("All", ""), ...values.map(value =>
      new Option(filterLabel(key, value), value)));
  }
  applied = {};
  renderFindings();
  if (report.findings.length) pick(report.findings[0].id, false);
}

const relationshipLabels = { reads_relation: "Source Table", reads_scope: "Query Reference",
  uses_subquery: "Subquery", uses_set_operand: "Set Operation Branch",
  correlates_to: "Correlated Reference", unresolved_input: "Unresolved Input" };

function renderEdges() {
  if (!model) return;
  const query = find("[data-edge-search]").value.trim().toLowerCase();
  const groups = new Map();
  for (const edge of model.edges) {
    const source = model.items.get(edge.source_id);
    const target = model.items.get(edge.target_id);
    const relation = relationshipLabels[edge.kind] || words(edge.kind);
    if (![source.label, source.id, target.label, target.id, relation].some(value => value.toLowerCase().includes(query))) continue;
    if (!groups.has(source.id)) groups.set(source.id, new Map());
    const group = groups.get(source.id);
    if (!group.has(relation)) group.set(relation, []);
    const button = option(target);
    button.dataset.dependencyEdge = JSON.stringify([edge.source_id, edge.kind, edge.target_id, edge.alias]);
    group.get(relation).push(button);
  }
  const result = miniTable(["Query / CTE", "Dependency Type", "Depends On"], []);
  const body = result.tBodies[0];
  for (const [id, relationships] of groups) {
    for (const [index, [type, targets]] of [...relationships].entries()) {
      const row = body.insertRow();
      if (!index) {
        const origin = el("th");
        origin.rowSpan = relationships.size;
        origin.append(option(model.items.get(id)));
        row.append(origin);
      }
      row.insertCell().textContent = type;
      row.insertCell().append(...targets);
    }
  }
  table.replaceChildren(result);
  reflectSelection();
}
find("[data-edge-search]").addEventListener("input", renderEdges);

let dialogOpener;
function openDialog(id, opener) {
  dialogOpener = opener;
  if (id === "filters") for (const filter of filters) filter.value = applied[filter.dataset.filter] || "";
  find(`#${id}`).showModal();
  if (id === "reading") renderSelection(false);
}
for (const dialog of workbench.querySelectorAll("dialog")) {
  dialog.addEventListener("close", () => dialogOpener?.focus());
}
workbench.addEventListener("click", event => {
  const button = event.target.closest("[data-open], [data-close], [data-help]");
  if (!button) return;
  if (button.hasAttribute("data-close")) button.closest("dialog").close();
  else if (button.dataset.help) {
    find("#help-title").textContent = button.dataset.help + " help";
    find("[data-help-intro]").textContent = help[button.dataset.help];
    openDialog("help", button);
  } else openDialog(button.dataset.open, button);
});
find("[data-glossary]").replaceChildren(...Object.entries(glossary).flatMap(([term, definition]) =>
  [el("dt", term), el("dd", definition)]));

function renderReading(note) {
  const selected = selection.current?.id;
  find("#reading-title").textContent = stale() ? "Finding Details · Previous Analysis" : "Finding Details";
  showSelected(find("[data-reading]"), model, selected, note);
  const all = visibleFindings();
  const index = all.findIndex(finding => finding.id === selected);
  find("[data-previous]").disabled = index <= 0;
  find("[data-next]").disabled = index === all.length - 1;
  find("[data-copy-details]").disabled = !selected;
  find("[data-jump]").disabled = !selected || stale();
}
for (const [direction, offset] of [["previous", -1], ["next", 1]]) {
  find(`[data-${direction}]`).addEventListener("click", () => {
    const all = visibleFindings();
    const index = all.findIndex(item => item.id === selection.current?.id);
    const next = all[index + offset];
    if (next) {
      location.textContent = stale() ? "Previous Analysis · Source navigation disabled" : "Use Go to SQL to locate the source.";
      pick(next.id, false);
    }
  });
}
find("[data-copy-details]").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(find("[data-reading]").textContent); }
  catch { location.textContent = "Clipboard unavailable."; }
});
find("[data-jump]").addEventListener("click", () => {
  if (stale()) return;
  find("#reading").close();
  renderSelection();
  editor.focus();
});

function clearWorkspace() {
  revision++;
  exampleRequest++;
  active = model = raw = lastError = null;
  submittedRevision = -1;
  showHistory = wasStale = false;
  applied = {};
  clearTimeout(staleTimer);
  find("[data-stale-notice]").hidden = true;
  grain.value = find("[data-counts]").textContent = scopeSearch.value = example.value = find("[data-edge-search]").value = "";
  for (const filter of filters) filter.replaceChildren(new Option("All", ""));
  for (const field of ["gap-summary", "edges", "coverage", "provenance", "json", "active-filters", "finding-count"]) {
    find(`[data-${field}]`).replaceChildren();
  }
  find("[data-clear-filters]").hidden = true;
  find("[data-structure]").replaceChildren(el("p", "Enter SQL or load an example.", "live-placeholder"));
  findings.replaceChildren(el("p", "Enter SQL or load an example.", "live-placeholder"));
  find("[data-graph]").dataset.emptyMessage = "Analyze SQL to explore dependencies.";
  find("#live-evidence-tab-graph").click();
  graph.render([], [], layout.orientation);
  selection.set(null);
  for (const dialog of workbench.querySelectorAll("dialog[open]")) dialog.close();
  editor.setState(EditorState.create({ extensions }));
  location.textContent = "Enter SQL or load an example.";
  renderState();
  editor.focus();
}

for (const button of workbench.querySelectorAll("[data-graph-action]")) {
  button.addEventListener("click", () => {
    const action = button.dataset.graphAction;
    if (action === "fit") graph.fit();
    else graph.zoom(action === "in" ? .8 : 1.25);
  });
}
workbench.addEventListener("keydown", event => {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== "f" ||
      layout.expandedPanel !== "dependencies" || event.target.closest("dialog")) return;
  event.preventDefault();
  openFind();
}, true);
graph.render([], []);
renderState();
