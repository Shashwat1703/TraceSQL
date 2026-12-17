import { el, miniTable, words } from "./static-report.js";

const profiles = {
  "1.1": "Native comparator",
  "1.2": "CSV-native",
  "1.3": "Generalized",
};

function section(title, content, open = false) {
  const details = el("details");
  details.open = open;
  details.append(el("summary", title), content);
  return details;
}

function values(entries) {
  const list = el("dl", undefined, "debug-evidence");
  for (const [label, value] of entries) {
    if (value != null) list.append(el("dt", label), el("dd", value));
  }
  return list;
}

export function debuggerReport(container, report, raw, { stale, stored }) {
  const native = report.native;
  const snapshot = native?.snapshot ?? report.snapshot;
  const grain = report.grain;
  const reconciliation = native?.reconciliation;
  const checkpoints = report.checkpoints ?? native?.checkpoints ?? [];
  const baseline = native?.baseline ?? report.baseline;
  const provenance = report.provenance;
  const profile = profiles[report.schema_version];
  const baselineState = native?.baseline_preserved ? "Verified" : report.baseline_verification === "verified" ? "Verified" :
    words(report.baseline_verification ?? "not_assessed");
  const summary = [
    ["Report profile", `${profile} · v${report.schema_version}`],
    ["Status", words(report.status)], ["Baseline", baselineState],
    ["Output rows", report.baseline_rows ?? baseline?.rows?.length], ["Checkpoints", checkpoints.length],
    ["Output grain", grain ? `${words(grain.outcome)} · ${grain.columns.join(", ")}` : null],
    ["Comparator", reconciliation?.comparator?.label],
    ["Comparator total", reconciliation?.comparator_total?.value],
    ["Observed total", reconciliation?.observed_total?.value],
    ["Net contribution change", reconciliation?.net_change],
  ];
  const label = stale ? "Previous diagnostics · Configuration changed" : stored ? "Stored synthetic report" : "Current diagnostics";
  container.replaceChildren(el("strong", label), values(summary));
  if (report.gaps?.length) {
    const gaps = el("ul");
    for (const gap of report.gaps) {
      const row = el("li", gap.detail ?? words(gap.code));
      row.append(" ", el("code", gap.code));
      gaps.append(row);
    }
    container.append(section("Diagnostic gaps", gaps, true));
  }
  if (baseline?.columns && baseline?.rows) {
    const preview = el("div", undefined, "debug-preview");
    preview.tabIndex = 0;
    preview.setAttribute("role", "region");
    preview.setAttribute("aria-label", "Baseline row preview");
    preview.append(miniTable(baseline.columns.map(column => column.name),
      baseline.rows.slice(0, 5).map(row => row.map(value => value === null ? "NULL" : value))));
    container.append(section("Baseline row preview · first 5 rows", preview));
  }
  if (checkpoints.length) {
    const details = el("div", undefined, "debug-preview");
    details.tabIndex = 0;
    details.append(miniTable(["Checkpoint", "Rows"], checkpoints.map(check =>
      [check.id, check.rows ?? check.population?.rows])));
    container.append(section("Logical checkpoint counts", details));
  }
  const changedKeys = native?.key_flow?.filter(key => key.input_rows !== key.output_rows) ?? [];
  if (changedKeys.length) {
    const details = el("div", undefined, "debug-preview");
    details.tabIndex = 0;
    details.append(miniTable(["Business key", "Input rows", "Output rows"], changedKeys.slice(0, 10)
      .map(key => [key.key ?? "NULL", key.input_rows, key.output_rows])));
    container.append(section(`Changed business keys · ${Math.min(10, changedKeys.length)} of ${changedKeys.length}`, details));
  }
  if (report.omitted_evidence_items || report.omitted_sections?.length || report.hidden_checkpoints?.length) {
    container.append(el("p", "The report omits some evidence or checkpoint details. See Report JSON for omission counts.", "debug-hint"));
  }
  container.append(
    section("Coverage", values(Object.entries(report.coverage ?? {}).map(([label, value]) => [words(label), words(value)]))),
    section("Provenance", values([
      ["Snapshot", snapshot?.id], ["Population", snapshot?.population],
      ["Declared completeness", words(snapshot?.completeness ?? report.ingestion?.completeness ?? "unknown")],
      ["CSV validation", report.ingestion?.outcome], ["Snapshot SHA-256", report.snapshot_sha256 ?? snapshot?.sha256],
      ["SQL SHA-256", provenance?.input_sha256], ["Engine profile", provenance?.profile],
    ])),
  );
  const limits = el("ul");
  limits.append(...(report.limitations ?? []).map(message => el("li", message)));
  container.append(section("Limitations", limits), section("Report JSON", el("pre", raw, "raw-report")));
}
