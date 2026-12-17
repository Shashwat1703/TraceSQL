import { dependencyGraph } from "./dependency-graph.js";
import { debuggerEvidence, comparableCount } from "./debugger-evidence.js";
import { amount, count, deltaText, evidenceTable, facts, heading, hint, retainedSummary, signed, waterfall } from "./debugger-result-components.js";
import { evidenceContent, joinEvidence, keyEvidence, predicateEvidence } from "./debugger-result-evidence.js";
import { sourceRange } from "./selection.js";
import { el, words } from "./static-report.js";

const profiles = { "1.1": "Native comparator", "1.2": "CSV-native", "1.3": "Generalized" };

export function debuggerResults(workspace, jumpToEditor) {
  const find = selector => workspace.querySelector(selector);
  const selectionStatus = find("[data-result-selection]");
  const scopeFilter = find("[data-result-scope-filter]");
  const jump = find("[data-result-jump]");
  const graph = dependencyGraph(find("[data-result-graph]"), node => selectNode(node.id), workspace,
    { label: "Logical query scopes and source relations", markerId: "result-graph-arrow", forward: true });
  let model, session, selected, activeNode, showGenerated, sourceLocation;
  let currentTab = "baseline";

  function selectNode(id) {
    const checkpoint = model.mapping.get(id);
    if (checkpoint) select(checkpoint, id);
    else {
      selected = undefined;
      activeNode = id;
      updateSelection();
    }
    scopeFilter.value = model.scopes.has(id) ? id : "";
    drawStageTable();
  }

  function select(id, node = model.stages.get(id)?.scopeId) {
    selected = id;
    activeNode = node;
    updateSelection();
  }

  function selectionButton(label, id, scope = false) {
    const button = el("button", label, "button result-choice");
    button.type = "button";
    button.dataset[scope ? "resultScope" : "resultCheckpoint"] = id;
    button.setAttribute("aria-pressed", String(id === (scope ? activeNode : selected)));
    button.onclick = () => scope ? selectNode(id) : select(id);
    return button;
  }

  function drawStageTable() {
    const stages = model.rows.filter(stage => !scopeFilter.value || stage.scopeId === scopeFilter.value);
    const host = find("[data-result-checkpoints]");
    if (!stages.length) {
      host.replaceChildren(hint(model.report.omitted_sections?.includes("checkpoint_plan") ?
        "The report byte budget excluded the checkpoint plan." : "No checkpoint evidence is available for this selection."));
      return;
    }
    const rows = stages.map(stage => {
      const delta = stage.group ? null : comparableCount(stage.inRows, stage.outRows);
      const keyCounts = stage.distinctAfter == null ? "Unavailable" : stage.distinctBefore == null ?
        count(stage.distinctAfter) : `${count(stage.distinctBefore)} → ${count(stage.distinctAfter)}`;
      const change = el("span", stage.group ? "Grouped output" : signed(delta));
      change.dataset.tone = delta > 0 ? "increase" : delta < 0 ? "decrease" : "reference";
      const output = stage.group && stage.outRows != null ? `${count(stage.outRows)} ${stage.outRows === 1 ? "group" : "groups"}` :
        count(stage.outRows);
      return [stage.scope, selectionButton(stage.operation, stage.id), count(stage.inRows), output, change,
        keyCounts, stage.verified ? "Verified" : "Detail unavailable"];
    });
    host.replaceChildren(evidenceTable("Logical checkpoint rows", ["Scope", "Operation", "In rows", "Output", "Row change",
      "Distinct keys", "Evidence"], rows, 30));
    revealSelectedStage();
  }

  function revealSelectedStage() {
    const host = find("[data-result-checkpoints]");
    const row = host.querySelector('[aria-pressed="true"]')?.closest("tr");
    if (!row) return;
    const bounds = host.getBoundingClientRect();
    const position = row.getBoundingClientRect();
    if (position.bottom > bounds.bottom) host.scrollTop += position.bottom - bounds.bottom;
    else if (position.top < bounds.top + 26) host.scrollTop += position.top - bounds.top - 26;
  }

  function drawSource() {
    const host = find("[data-result-source]");
    const counterpart = model.scopes.get(activeNode);
    const isRoot = activeNode === "query";
    const outline = session.outline?.nodes.find(node => isRoot ? node.type === "root" :
      counterpart ? node.type === "scope" && node.label === counterpart.name :
      node.type === "relation" && node.label === model.nodes.find(item => item.id === activeNode)?.label);
    const range = session.sql != null ? sourceRange(session.sql, outline?.fragment, { raw: true }) : null;
    sourceLocation = !session.stale && range ? range : null;
    jump.disabled = sourceLocation === null;
    find("[data-result-location]").textContent = session.stale ? "Historical source navigation disabled" :
      range ? "Verified SQL excerpt" : "Source location unavailable";
    if (session.sql == null) {
      host.replaceChildren(hint("Original SQL is unavailable for this report."));
      return;
    }
    const fragment = document.createDocumentFragment();
    let offset = 0;
    let highlighted;
    for (const [index, text] of session.sql.split("\n").entries()) {
      const line = el("div", undefined, "result-code-line");
      const lineNumber = el("span", String(index + 1));
      lineNumber.setAttribute("aria-hidden", "true");
      const code = el("code");
      if (range && range.start >= offset && range.start < offset + text.length) {
        const from = range.start - offset, to = Math.min(range.end - offset, text.length);
        code.append(text.slice(0, from), el("mark", text.slice(from, to)), text.slice(to));
        highlighted = line;
      } else code.textContent = text;
      line.append(lineNumber, code);
      fragment.append(line);
      offset += text.length + 1;
    }
    host.replaceChildren(fragment);
    host.scrollTop = highlighted ? host.scrollTop + highlighted.getBoundingClientRect().top -
      host.getBoundingClientRect().top - host.clientHeight / 3 : 0;
  }

  function drawDetail() {
    const area = find("[data-result-detail]");
    const stage = model.stages.get(selected);
    const scope = model.scopes.get(activeNode);
    const source = model.inputs.get(activeNode);
    area.replaceChildren();
    if (!stage) {
      if (scope) area.append(heading(scope.name ?? "Final query", "h3"),
        hint(scope.coverage === "unused" ? "This CTE is outside the final query's dependency closure." : "Checkpoint detail is unavailable."),
        facts([["Scope coverage", words(scope.coverage)], ["Declared output columns", scope.output_columns.map(column => column.name).join(", ")]]));
      else if (source) area.append(heading(source.relation, "h3"),
        facts([["Snapshot rows", count(source.rows)], ["Columns", source.columns.map(column => column.name).join(", ")]]));
      else area.append(hint("Select a scope or checkpoint with retained evidence."));
      return;
    }
    const detail = el("div", undefined, "result-detail-heading");
    detail.append(heading(`${stage.scope} · ${stage.operation}`, "h3"), badge(stage.verified ? "Verified" : "Detail unavailable",
      stage.verified ? "verified" : "unavailable"));
    area.append(detail, facts([
      ["Input rows", count(stage.inRows)], [stage.group ? "Output groups" : "Output rows", count(stage.outRows)],
      ...(stage.group ? [] : [["Row change", signed(comparableCount(stage.inRows, stage.outRows))]]),
    ]));
    if (stage.matches) area.append(joinEvidence(stage.matches));
    if (stage.predicate) area.append(heading("WHERE Outcomes"), predicateEvidence(stage.predicate));
    if (stage.verified) area.append(heading("Business-Key Multiplicity"), keyEvidence(stage.keys));
    else area.append(hint("The plan names this checkpoint. Its observed population and key evidence are unavailable in this report."));
    if (stage.columns?.length) {
      const schema = el("details");
      schema.append(el("summary", "Checkpoint Schema"),
        facts(stage.columns.map(column => [column.name, column.logical_type])));
      area.append(schema);
    }
    const generated = model.queries.find(query => query.id === stage.id);
    if (generated) {
      const button = el("button", "View Generated SQL", "button");
      button.onclick = () => {
        const tab = find("#debug-evidence-tab-sql");
        tab.click();
        showGenerated?.(generated.id);
        tab.focus();
      };
      area.append(button);
    }
    area.scrollTop = 0;
  }

  function drawTab(tab) {
    const target = find(`[data-result-evidence="${tab}"]`);
    target.replaceChildren(evidenceContent(tab, model, session.raw, model.stages.get(selected),
      session.sql, callback => { showGenerated = callback; }));
  }

  function updateSelection() {
    graph.select(activeNode);
    for (const button of workspace.querySelectorAll("[data-result-scope], [data-result-checkpoint]")) {
      const pressed = button.dataset.resultScope ? button.dataset.resultScope === activeNode :
        button.dataset.resultCheckpoint === selected;
      button.setAttribute("aria-pressed", String(pressed));
    }
    revealSelectedStage();
    const stage = model.stages.get(selected);
    selectionStatus.textContent = stage ? `Selected ${stage.scope}, ${stage.operation}` :
      `Selected ${model.nodes.find(item => item.id === activeNode)?.label ?? "scope"}`;
    drawSource();
    drawDetail();
    if (currentTab === "keys") drawTab(currentTab);
    if (currentTab === "sql" && stage && model.queries.some(query => query.id === stage.id)) showGenerated?.(stage.id);
  }

  function badge(text, tone) {
    const node = el("span", text, "result-badge");
    node.dataset.tone = tone;
    return node;
  }

  function drawSummary() {
    const { report, native, snapshot, baselineRows, baselineStatus } = model;
    const reconciliation = native?.reconciliation;
    const context = [session.title, session.stale ? "Previous diagnostics · Configuration changed" :
      session.stored ? "Stored synthetic report" : "Current diagnostics",
    `${profiles[report.schema_version]} · v${report.schema_version}`, snapshot?.id].filter(Boolean);
    find("[data-result-context]").textContent = context.join(" · ");
    find("[data-result-badges]").replaceChildren(badge(words(report.status), report.status === "completed" ? "verified" : "partial"),
      badge(`Baseline ${words(baselineStatus).toLowerCase()}`, baselineStatus === "verified" ? "verified" : "unavailable"),
      ...(report.coverage.attribution === "partial" ? [badge("Business-key attribution partial", "partial")] : []),
      ...(snapshot ? [badge(`Population declared ${snapshot.completeness}`, snapshot.completeness === "complete" ? "reference" : "partial")] : []));
    const notice = find("[data-result-omissions]");
    const omissions = [
      report.hidden_checkpoints ? `${count(report.hidden_checkpoints)} checkpoints excluded from report detail` : "",
      report.omitted_evidence_items ? `${count(report.omitted_evidence_items)} detail items omitted` : "",
      report.omitted_sections?.length ? `Sections omitted by byte budget · ${report.omitted_sections.map(words).join(", ")}` : "",
    ].filter(Boolean);
    notice.hidden = !omissions.length;
    notice.textContent = omissions.length ? `Partial evidence · ${omissions.join(" · ")}` : "";
    const output = model.stages.get("output");
    const incoming = model.stages.get("input");
    const retained = retainedSummary(report.contributions?.find(item => item.output_checkpoint_id === "query/output"));
    const metrics = reconciliation ? [
      ["Reference Total", amount(reconciliation.comparator_total), reconciliation.comparator.label, "reference"],
      ["Observed Total", amount(reconciliation.observed_total), `${count(baselineRows)} final output rows`, "observed"],
      ["Net Contribution Change", deltaText(reconciliation.net_change), "Observed minus reference",
        reconciliation.net_change?.startsWith("-") ? "decrease" : "increase"],
      ["Distinct Business Keys", incoming?.distinctAfter == null || output?.distinctAfter == null ? "Unavailable" :
        `${count(incoming.distinctAfter)} → ${count(output.distinctAfter)}`, `Input to retained population · ${count(incoming?.outRows)} → ${count(output?.outRows)} rows`, "reference"],
    ] : [
      ["Snapshot Source Rows", count(model.sourceRows), `${count(snapshot?.inputs.length)} registered relations`, "reference"],
      ["Final Output Rows", count(baselineRows), `Baseline ${words(baselineStatus).toLowerCase()}`, "observed"],
      ["Checkpoint Evidence", model.rows.length ? `${model.rows.filter(stage => stage.verified).length} / ${model.rows.length}` :
        "Unavailable", "Retained observations / planned checkpoints", "reference"],
      ["Declared Grain", report.grain ? words(report.grain.outcome) : "Unavailable",
        report.grain?.columns.join(", ") ?? "No grain evidence in report", report.grain?.outcome === "satisfied" ? "verified" : "reference"],
      ...(retained ? [["Retained Non-NULL Total", retained.value,
        `${count(retained.nullGroups)} ${retained.nullGroups === 1 ? "group has a NULL aggregate" : "groups have NULL aggregates"}`, "observed"]] : []),
    ];
    find("[data-result-metrics]").replaceChildren(...metrics.map(([label, value, context, tone]) => {
      const card = el("div", undefined, "result-metric");
      card.append(el("span", label), el("strong", value), el("small", context));
      card.dataset.tone = tone;
      return card;
    }));
  }

  function mount(next) {
    session = next;
    model = debuggerEvidence(next.data);
    selected = model.defaultStage;
    activeNode = model.stages.get(selected)?.scopeId;
    workspace.classList.toggle("result-native", !model.generalized);
    drawSummary();
    const scopeOptions = [...model.scopes.values()];
    scopeFilter.replaceChildren(new Option("All scopes", ""), ...scopeOptions.map(scope => new Option(scope.name ?? "Final query", scope.id)));
    scopeFilter.closest("label").hidden = !scopeOptions.length;
    find("[data-result-scopes]").replaceChildren(...scopeOptions.map(scope =>
      selectionButton(scope.name ?? "Final query", scope.id, true)));
    find("[data-result-graph-tools]").hidden = !model.generalized;
    find("[data-result-graph]").hidden = !model.generalized;
    graph.render(model.nodes, model.edges);
    const pipeline = find("[data-result-pipeline]");
    pipeline.hidden = model.generalized || !model.rows.length;
    pipeline.replaceChildren(...model.rows.map(stage => {
      const button = selectionButton(stage.operation, stage.id);
      button.append(el("small", `${count(stage.outRows)} ${stage.group ? stage.outRows === 1 ? "group" : "groups" :
        stage.outRows === 1 ? "row" : "rows"}`));
      return button;
    }));
    const waterfallPanel = find("[data-result-waterfall]");
    waterfallPanel.hidden = !model.native?.reconciliation;
    waterfallPanel.replaceChildren(heading("Contribution Reconciliation Waterfall", "h3"), waterfall(model.native?.reconciliation));
    drawStageTable();
    currentTab = "baseline";
    for (const tab of workspace.querySelectorAll("[data-result-evidence]")) tab.replaceChildren();
    find("#debug-evidence-tab-baseline").click();
    updateSelection();
  }

  scopeFilter.onchange = drawStageTable;
  jump.onclick = () => { if (sourceLocation) jumpToEditor(sourceLocation, session); };
  find("[data-tabs]").addEventListener("tracesql:tabchange", ({ detail }) => {
    if (!model) return;
    currentTab = detail.getAttribute("aria-controls").replace("debug-evidence-", "");
    drawTab(currentTab);
  });
  return {
    mount,
    clear() {
      model = session = selected = activeNode = showGenerated = sourceLocation = null;
      graph.render([], []);
      for (const attribute of ["badges", "metrics", "checkpoints", "scopes", "source", "detail", "pipeline",
        "waterfall", "evidence", "context", "omissions", "selection", "location", "scope-filter"]) {
        for (const element of workspace.querySelectorAll(`[data-result-${attribute}]`)) element.replaceChildren();
      }
      delete workspace.dataset.rendered;
    },
  };
}
