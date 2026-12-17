import { dependencyGraph } from "./dependency-graph.js";
import { dependencyTable } from "./dependency-table.js";
import { debuggerDatasets } from "./debugger-datasets.js";
import { debuggerReport } from "./debugger-report.js";
import { debuggerResults } from "./debugger-results.js";
import { downloadReport } from "./download-report.js";
import { investigationRevision } from "./investigation-revision.js";
import { createSelection, sourceRange } from "./selection.js";
import { diagnosticLabels, diagnosticRange, matchesSource, reportDiagnostics } from "./sql-diagnostics.js";
import { el, words } from "./static-report.js";
import { workbenchEditor } from "./workbench-editor.js";
import { workbenchLayout } from "./workbench-layout.js";

const root = document.querySelector("[data-debugger]");
const find = selector => root.querySelector(selector);
const local = root.dataset.mode === "local";
const examplePicker = find("#debug-example");
const results = find("[data-results]");
const status = find("[data-status]");
const message = find("[data-message]");
const runButton = find("[data-run]");
const validateButton = find("[data-validate]");
const exportButton = find("[data-export]");
const historyButton = find("[data-history]");
const viewResultsButton = find("[data-view-results]");
const resultWorkspace = find("[data-result-workspace]");
const configurationGrid = find(".live-grid");
const profileSelect = find("[data-profile]");
const keySelect = find("[data-key]");
const selection = createSelection(root);
const requests = investigationRevision();
const names = {
  editor: "SQL Editor", datasets: "Dataset Mapping", dependencies: "Dependency Explorer",
  settings: "Investigation Settings", results: "Diagnostic Results",
};
const versions = { "native": "1.1", "csv-native": "1.2", generalized: "1.3" };
const capabilities = {
  native: "One SELECT and up to one INNER or LEFT equijoin. Requires a supplied contribution comparator. The native report records typed snapshot provenance.",
  "csv-native": "One SELECT and up to one INNER or LEFT equijoin. Includes CSV validation provenance. A supplied comparator is optional for grouped SUM.",
  generalized: "Nonrecursive CTEs, sequential supported JOINs, declared output grain and an optional grain reference.",
};

let outline;
let outlinePending = false;
let outlineVerified = false;
let result;
let readyAt = -1;
let historyShown = false;
let validationIssues = [];
let formError;
let discoveryVersion = 0;
let discoveryTimer;
let updating = false;
let exampleTitle = "";
let referenceKind = "grain";
const referenceTexts = { grain: "", comparator: "" };
const graph = dependencyGraph(find("[data-graph]"), node => selectNode(node), root);
const layout = workbenchLayout(root, names, drawGraph, {
  key: "tracesql.debugger.layout.v1",
  slots: { left: "editor", centerTop: "datasets", centerBottom: "dependencies",
    rightTop: "settings", rightBottom: "results" },
  limits: {
    left: [31, 20, 43, "SQL Editor width"],
    right: [27, 22, 39, "Settings and results width"],
    editor: [63, 38, 78, "Dataset Mapping height"],
    findings: [56, 32, 76, "Investigation Settings height"],
  },
});
const sqlEditor = workbenchEditor(root, layout, {
  label: "DuckDB SQL", readOnly: !local, onEdit: () => { if (!updating) sourceEdited(); },
});
const { editor, buffer } = sqlEditor;
const datasets = debuggerDatasets(root, { local, edited, changed: configurationChanged, post });
const visualResults = debuggerResults(resultWorkspace, (range, session) => {
  if (result?.id !== session.id || requests.stale(result) || session.sql !== buffer()) return;
  toggleResults(false);
  find("[data-location]").textContent = "Verified SQL excerpt · Diagnostic results";
  sqlEditor.jump(range.start, range.end);
});

function toggleResults(open, focus = false) {
  resultWorkspace.hidden = !open;
  configurationGrid.hidden = open;
  find('[data-open="layout"]').hidden = open;
  viewResultsButton.textContent = open ? "View Configuration" : "View Results";
  viewResultsButton.setAttribute("aria-expanded", String(open));
  if (open) {
    renderResultExplorer(requests.stale(result));
    if (focus) find("#debug-result-heading").focus({ preventScroll: true });
  } else if (focus) (viewResultsButton.hidden ? examplePicker : viewResultsButton).focus();
}

function renderResultExplorer(stale) {
  const signature = `${result.id}-${stale}`;
  if (resultWorkspace.dataset.rendered === signature) return;
  resultWorkspace.dataset.rendered = signature;
  visualResults.mount({ ...result, stale });
}

function profile() { return profileSelect?.value ?? result?.data.mode ?? "generalized"; }

async function request(url, init) {
  const response = await fetch(url, init);
  const raw = await response.text();
  let data;
  try { data = JSON.parse(raw); }
  catch { throw new Error("The workbench could not read the server response. Try again."); }
  if (!response.ok || data.error) throw new Error(data.error?.message ?? "The debugger request failed. Try again.");
  return { data, raw };
}

function post(action, payload) {
  return request(`/api/data-debugger/${action}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
}

function edited() {
  requests.invalidate();
  readyAt = -1;
  validationIssues = [];
  formError = "";
  historyShown = false;
  datasets.report(null);
  showOutlineDiagnostics();
}

function sourceEdited(delay = 250) {
  outline = null;
  outlineVerified = false;
  edited();
  outlinePending = Boolean(buffer().trim());
  const order = ++discoveryVersion;
  clearTimeout(discoveryTimer);
  datasets.sources([], name => name);
  selection.set(null);
  drawGraph();
  drawEdges();
  renderState();
  if (outlinePending) discoveryTimer = setTimeout(() => discover(order), delay);
}

async function discover(order) {
  const sql = buffer(), submittedProfile = profile();
  try {
    const { data } = await post("discover", { sql, profile: submittedProfile });
    const verified = await matchesSource(sql, data.input_sha256, { raw: true });
    if (order !== discoveryVersion || sql !== buffer() || submittedProfile !== profile()) return;
    setOutline(data, submittedProfile, verified);
  } catch (error) {
    if (order === discoveryVersion) formError = error.message;
  } finally {
    if (order === discoveryVersion) {
      outlinePending = false;
      renderState();
    }
  }
}

function setOutline(data, diagnosticProfile, verified) {
  outline = data;
  outlineVerified = verified;
  datasets.sources(data.relations, diagnosticProfile === "generalized" ? name =>
    name.replace(/[A-Z]/g, letter => letter.toLowerCase()) : name => name);
  showOutlineDiagnostics();
  drawGraph();
  drawEdges();
}

function showOutlineDiagnostics() {
  const located = outline ? reportDiagnostics(outline).map(diagnostic => ({
    diagnostic, range: outlineVerified ? diagnosticRange(buffer(), diagnostic, { raw: true }) : null,
  })) : [];
  sqlEditor.mark(located);
  renderSqlIssues(outline?.gaps ?? [], located);
}

function selectNode(node) {
  selection.set({ kind: node.type, id: node.id, scopeId: node.id });
  if (!outlineVerified) return;
  const range = sourceRange(buffer(), node.fragment, { raw: true });
  if (!range) return;
  find("[data-location]").textContent = `Verified SQL excerpt · ${node.label}`;
  sqlEditor.jump(range.start, range.end);
}

function drawGraph() {
  graph.render(outline?.nodes ?? [], outline?.edges ?? [], layout.orientation);
  graph.select(selection.current?.id);
}

function drawEdges() {
  const target = find("[data-edges]");
  if (!outline?.edges.length) {
    target.replaceChildren(el("p", "Dependencies appear for supported SQL with detected sources.", "live-placeholder"));
    return;
  }
  const items = new Map(outline.nodes.map(node => [node.id, node]));
  const table = dependencyTable({ items, edges: outline.edges }, find("[data-edge-search]").value, node => {
    const button = el("button", node.label, "button live-select");
    button.type = "button";
    button.dataset.outlineNode = node.id;
    button.setAttribute("aria-pressed", String(selection.current?.id === node.id));
    button.onclick = () => selectNode(node);
    return button;
  });
  target.replaceChildren(table);
}

root.addEventListener("tracesql:selectionchange", ({ detail }) => {
  graph.select(detail?.id);
  for (const button of root.querySelectorAll("[data-outline-node]"))
    button.setAttribute("aria-pressed", String(button.dataset.outlineNode === detail?.id));
});
find("[data-edge-search]").addEventListener("input", drawEdges);

function renderSqlIssues(gaps, located = []) {
  const host = find("[data-sql-issues]");
  host.hidden = !gaps.length;
  host.replaceChildren();
  for (const gap of gaps) {
    const diagnostic = located.find(item => item.diagnostic.code === (gap.diagnostic_code ?? gap.code));
    host.append(el("strong", diagnosticLabels[diagnostic?.diagnostic.kind] ?? words(gap.code)),
      el("p", gap.guidance ?? gap.detail));
    if (!diagnostic?.range) continue;
    const { from, to } = diagnostic.range;
    const jump = el("button", "Go to SQL location", "button");
    jump.dataset.diagnosticJump = "";
    jump.onclick = () => sqlEditor.jump(from, to);
    host.append(jump);
  }
}

function configurationChanged() {
  if (local) {
    const previous = keySelect.value;
    const required = profile() !== "generalized";
    keySelect.replaceChildren(new Option(required ? "Choose a VARCHAR key…" : "No business key", ""));
    for (const key of datasets.keys())
      keySelect.append(new Option(`${key.relation} · ${key.column}`, JSON.stringify(key)));
    if ([...keySelect.options].some(option => option.value === previous)) keySelect.value = previous;
  }
  renderState();
}

function configureProfile() {
  const current = profile();
  const generalized = current === "generalized";
  find("[data-capability]").textContent = capabilities[current];
  for (const element of root.querySelectorAll("[data-generalized]")) element.hidden = !generalized;
  referenceKind = generalized ? "grain" : "comparator";
  find("[data-reference]").value = referenceTexts[referenceKind];
  const name = generalized ? "Grain reference" : "Contribution comparator";
  find("[data-reference-label]").textContent = current === "native" ? name + " (required)" : name + " (optional)";
  find("[data-reference-input-label]").textContent = name + " JSON";
  find("[data-reference-hint]").textContent = generalized ?
    'Provide source_id, population, types and rows. Use strings for values and JSON null for NULL. Types must match the output grain in order.' :
    'Provide label, source_id and rows of key, group and value. Use strings for values and JSON null for NULL. Group values follow the query’s grouping order.';
}

function configurationProblems() {
  if (!buffer().trim()) return ["Enter DuckDB SQL or load a synthetic example."];
  if (outlinePending) return ["Detecting SQL sources…"];
  if (outline?.gaps.length) return [outline.gaps[0].guidance ?? outline.gaps[0].detail];
  if (!outline) return ["Edit the SQL or reload an example to retry source discovery."];
  if (!outline.relations.length) return ["Use a supported SELECT that reads at least one mapped source."];
  const problems = datasets.problems();
  if (problems.length) return problems;
  if (!find("[data-snapshot]").value.trim()) return ["Enter a snapshot label."];
  if (profile() !== "generalized" && !keySelect.value) return ["Choose a VARCHAR business key for the left input."];
  const reference = find("[data-reference]").value.trim();
  if (profile() === "native" && !reference) return ["Supply contribution comparator JSON."];
  if (profile() === "generalized" && reference && !find("[data-grain]").value.trim())
    return ["Declare output grain before attaching a grain reference."];
  if (reference) {
    try {
      const value = JSON.parse(reference);
      if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error();
    } catch { return ["Provide the reference as a valid JSON object."]; }
  }
  return [];
}

function renderState() {
  const stale = requests.stale(result);
  const active = requests.active;
  const problems = local ? configurationProblems() : [];
  const ready = readyAt === requests.value && !problems.length && !validationIssues.length && !formError;
  let state = local ? "empty" : "stored";
  let detail = local ? "Enter DuckDB SQL or load a synthetic example." :
    "Choose a synthetic example. Custom uploads and diagnostic runs are unavailable in public demo mode.";
  if (active) {
    state = "working";
    detail = { example: "Loading registered example…", validate: "Validating typed datasets and configuration…",
      run: "Running diagnostics on the validated snapshot…" }[active.kind];
  } else if (formError || validationIssues.length) {
    state = "rejected";
    detail = formError || validationIssues[0].detail;
  } else if (stale) {
    state = "stale";
    detail = ready ? "Configuration validated. Run Diagnostics to replace previous results." :
      `Previous diagnostics are stale. ${problems[0] ?? "Validate the current configuration."}`;
  } else if (result) {
    state = result.data.status;
    detail = result.stored ? `${exampleTitle} · Stored synthetic report` :
      "Review diagnostic evidence for the submitted snapshot and its declared population.";
  } else if (local && buffer().trim()) {
    state = ready ? "ready" : "incomplete";
    detail = ready ? "Configuration validated. Ready to run diagnostics." :
      problems[0] ?? "Validate the typed datasets and investigation settings.";
  }

  status.textContent = { empty: "Empty workspace", stored: "Stored preview", working: "Working",
    ready: "Ready to run", incomplete: "Configuration pending", stale: "Stale report" }[state] ?? words(state);
  status.dataset.liveStatus = state;
  if (message.textContent !== detail) message.textContent = detail;
  root.classList.toggle("has-stale-report", stale);
  historyButton.hidden = !stale;
  historyButton.textContent = historyShown ? "Hide Previous Results" : "View Previous Results";
  exportButton.disabled = !result || (stale && !historyShown);
  exportButton.textContent = stale ? "Export stale JSON" : "Export JSON";
  viewResultsButton.hidden = exportButton.disabled;
  if (!resultWorkspace.hidden) {
    if (viewResultsButton.hidden) toggleResults(false, resultWorkspace.contains(document.activeElement));
    else renderResultExplorer(stale);
  }
  if (local) {
    validateButton.disabled = Boolean(active || problems.length);
    runButton.disabled = Boolean(active || !ready);
  }
  const lines = editor.state.doc.lines - Number(buffer().endsWith("\n"));
  find("[data-lines]").textContent = `${lines} ${lines === 1 ? "line" : "lines"}`;
  const validation = find("[data-validation]");
  const signature = JSON.stringify(validationIssues);
  if (validation.dataset.signature !== signature) {
    validation.dataset.signature = signature;
    validation.replaceChildren(...validationIssues.map(entry => {
      const context = [entry.relation, entry.record ? `record ${entry.record}` : null, entry.column].filter(Boolean);
      const card = el("p", context.length ? `${context.join(" · ")} · ${entry.detail}` : entry.detail, "debug-validation-error");
      card.append(" ", el("code", entry.code));
      return card;
    }));
  }

  const resultState = result && (!stale || historyShown) ? `${result.id}-${stale}` : stale ? "stale" : "empty";
  if (results.dataset.rendered === resultState) return;
  results.dataset.rendered = resultState;
  if (result && (!stale || historyShown)) debuggerReport(results, result.data, result.raw, { stale, stored: result.stored });
  else results.replaceChildren(el("p", stale ? "Previous diagnostics are hidden because the configuration changed." :
    local ? "Run Diagnostics to view evidence from the validated snapshot." : "Load an example to view its stored report.", "debug-hint"));
  results.scrollTop = 0;
}

function payload() {
  const sourceData = datasets.payload();
  const configuration = {
    snapshot_id: find("[data-snapshot]").value.trim(), completeness: find("[data-completeness]").value,
    sources: sourceData.sources,
  };
  if (keySelect.value) configuration.business_key = JSON.parse(keySelect.value);
  const reference = find("[data-reference]").value.trim();
  if (profile() === "generalized") {
    const grain = find("[data-grain]").value.trim();
    if (grain) {
      configuration.grain = { columns: grain.split(",").map(name => name.trim()), null_policy: find("[data-null-policy]").value };
      if (reference) configuration.grain.reference = JSON.parse(reference);
    }
  } else if (reference) configuration.comparator = JSON.parse(reference);
  return { sql: buffer(), profile: profile(), files: sourceData.files, configuration };
}

let resultId = 0;
async function submit(kind) {
  if (requests.active || configurationProblems().length || (kind === "run" && readyAt !== requests.value)) return;
  const submitted = payload();
  const request = requests.begin(kind);
  formError = "";
  validationIssues = [];
  renderState();
  try {
    const { data, raw } = await post(kind, submitted);
    if (!requests.current(request)) return;
    if (data.schema_version === versions[submitted.profile]) {
      const verified = await matchesSource(submitted.sql, data.provenance?.input_sha256, { raw: true });
      if (!requests.current(request)) return;
      if (!verified) throw new Error("The diagnostic report does not match the submitted SQL.");
      const located = reportDiagnostics(data).map(diagnostic => ({
        diagnostic, range: diagnosticRange(submitted.sql, diagnostic, { raw: true }),
      }));
      if (located.length) {
        sqlEditor.mark(located);
        renderSqlIssues(data.gaps, located);
      }
      result = { id: ++resultId, revision: request.revision, data, raw, stored: false,
        sql: submitted.sql, outline: outlineVerified ? outline : null };
      historyShown = false;
      layout.reveal("results");
    } else if (typeof data.ready === "boolean") {
      readyAt = data.ready ? request.revision : -1;
      validationIssues = data.issues;
      datasets.report(data.ingestion);
    } else throw new Error("Unexpected diagnostic response.");
  } catch (error) {
    if (requests.current(request)) formError = error.message;
  } finally {
    if (requests.current(request)) {
      requests.finish(request);
      renderState();
    }
  }
}

async function loadExample(slug) {
  if (!slug || ![...examplePicker.options].some(option => option.value === slug)) return;
  const active = requests.begin("example");
  formError = "";
  renderState();
  try {
    const { data } = await request(`/data-debugger/examples/${slug}`);
    const report = local ? null : await request(`/data-debugger/examples/${slug}/report`);
    const verified = report && await matchesSource(data.sql, data.outline.input_sha256, { raw: true });
    const reportVerified = report && await matchesSource(data.sql, report.data.provenance?.input_sha256, { raw: true });
    if (!requests.current(active)) return;
    if (report && !reportVerified) throw new Error("The stored report does not match the registered SQL.");
    const keepResultsOpen = report && !resultWorkspace.hidden;
    requests.finish(active);
    edited();
    updating = true;
    sqlEditor.setSource(data.sql);
    exampleTitle = data.title;
    if (local) {
      profileSelect.value = data.profile;
      find("[data-snapshot]").value = data.configuration.snapshot_id;
      find("[data-completeness]").value = data.configuration.completeness;
      find("[data-grain]").value = data.configuration.grain?.columns.join(", ") ?? "";
      find("[data-null-policy]").value = data.configuration.grain?.null_policy ?? "reject";
      referenceTexts.grain = data.configuration.grain?.reference ? JSON.stringify(data.configuration.grain.reference, null, 2) : "";
      referenceTexts.comparator = data.configuration.comparator ? JSON.stringify(data.configuration.comparator, null, 2) : "";
      configureProfile();
      datasets.load(data);
      keySelect.value = JSON.stringify(data.configuration.business_key);
      sourceEdited(0);
    } else {
      datasets.load(data);
      setOutline(data.outline, data.profile, verified);
      find("[data-example-settings]").replaceChildren(el("strong", exampleTitle),
        el("p", capabilities[data.profile]), el("p", `Population completeness · ${words(data.configuration.completeness)}`));
      result = { id: ++resultId, revision: requests.value, ...report, stored: true, title: data.title,
        sql: data.sql, outline: verified ? data.outline : null };
    }
    updating = false;
    renderState();
    if (keepResultsOpen) toggleResults(true);
  } catch (error) {
    updating = false;
    if (!requests.current(active)) return;
    requests.finish(active);
    formError = error.message;
    renderState();
  }
}

function clearWorkspace() {
  edited();
  discoveryVersion++;
  clearTimeout(discoveryTimer);
  outline = result = null;
  visualResults.clear();
  outlinePending = outlineVerified = false;
  exampleTitle = "";
  examplePicker.value = "";
  selection.set(null);
  datasets.clear();
  datasets.sources([], name => name);
  if (local) {
    profileSelect.value = "generalized";
    find("[data-snapshot]").value = "Local CSV snapshot";
    find("[data-completeness]").value = "unknown";
    find("[data-grain]").value = "";
    find("[data-null-policy]").value = "reject";
    referenceTexts.grain = referenceTexts.comparator = "";
    configureProfile();
  } else {
    find("[data-example-settings]").replaceChildren(el("p", "Load a stored synthetic example to see its profile and population.", "debug-hint"));
  }
  find("[data-edge-search]").value = "";
  find("#debug-deps-tab-graph").click();
  find("[data-location]").textContent = "One DuckDB SELECT";
  sqlEditor.reset();
  renderSqlIssues([]);
  drawGraph();
  drawEdges();
  renderState();
  find("#clear-confirmation").close();
  layout.reveal("editor");
  editor.focus();
}

if (local) {
  profileSelect.addEventListener("change", () => { configureProfile(); sourceEdited(0); });
  for (const field of ["snapshot", "completeness", "key", "grain", "null-policy", "reference"])
    find(`[data-${field}]`).addEventListener("input", event => {
      if (field === "reference") referenceTexts[referenceKind] = event.target.value;
      edited();
      renderState();
    });
  validateButton.onclick = () => submit("validate");
  runButton.onclick = () => submit("run");
}

let dialogOpener;
root.addEventListener("click", event => {
  const button = event.target.closest("[data-open], [data-close], [data-clear]");
  if (!button) return;
  if (button.hasAttribute("data-close")) button.closest("dialog").close();
  else {
    dialogOpener = button;
    find(`#${button.dataset.open ?? "clear-confirmation"}`).showModal();
  }
});
for (const dialog of root.querySelectorAll("dialog")) dialog.addEventListener("close", () => {
  if (dialogOpener) dialogOpener.focus();
});
find("[data-confirm-clear]").onclick = () => { dialogOpener = null; clearWorkspace(); };
historyButton.onclick = () => { historyShown = !historyShown; renderState(); };
viewResultsButton.onclick = () => toggleResults(resultWorkspace.hidden, true);
resultWorkspace.addEventListener("keydown", event => {
  if (event.key === "Escape") toggleResults(false, true);
  if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "f" && !requests.stale(result)) {
    event.preventDefault();
    toggleResults(false);
    sqlEditor.openFind();
  }
});
exportButton.onclick = () => {
  if (!exportButton.disabled) downloadReport(result.raw,
    `tracesql-debugger-${requests.stale(result) ? "stale-" : ""}v${result.data.schema_version}.json`);
};
examplePicker.onchange = () => {
  const slug = examplePicker.value;
  examplePicker.value = "";
  loadExample(slug);
};
if (local) configureProfile();
datasets.clear();
drawGraph();
drawEdges();
renderState();
examplePicker.disabled = false;
if (root.dataset.example) loadExample(root.dataset.example);
