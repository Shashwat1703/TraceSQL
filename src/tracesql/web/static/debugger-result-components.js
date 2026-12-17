import { el, miniTable } from "./static-report.js";

export const unavailable = "Unavailable";
export const count = value => value == null ? unavailable : value.toLocaleString("en-US");
export const cell = value => value === null ? "NULL" : value === undefined ? unavailable : String(value);
export const signed = value => value == null ? unavailable : value > 0 ? `+${value}` : String(value);
export const amount = value => value?.state === "value" ? value.value :
  value?.state === "null" ? "NULL" : value?.state === "absent" ? "Absent" : unavailable;
export const deltaText = value => value == null ? unavailable :
  value.startsWith("-") || /^0(?:\.0+)?$/.test(value) ? value : `+${value}`;
export const hint = message => el("p", message, "result-hint");

export function heading(label, level = "h4") {
  return el(level, label, "result-section-heading");
}

export function facts(entries) {
  const list = el("dl", undefined, "result-facts");
  for (const [label, value] of entries) list.append(el("dt", label), el("dd", value ?? unavailable));
  return list;
}

export function evidenceTable(label, headers, rows, pageSize = 12) {
  const region = el("div", undefined, "result-table-scroll");
  region.tabIndex = 0;
  region.setAttribute("role", "region");
  region.setAttribute("aria-label", label);
  if (rows.length <= pageSize) {
    region.append(miniTable(headers, rows));
    return region;
  }
  const out = el("div", undefined, "result-collection");
  const footer = el("div", undefined, "result-pager");
  const previous = el("button", "Previous page", "button");
  const next = el("button", "Next page", "button");
  const status = el("span");
  status.setAttribute("role", "status");
  footer.append(previous, status, next);
  out.append(region, footer);
  let index = 0;
  function render() {
    const end = Math.min(index + pageSize, rows.length);
    region.replaceChildren(miniTable(headers, rows.slice(index, end)));
    region.scrollTop = 0;
    status.textContent = `${index + 1}–${end} of ${count(rows.length)} rows`;
    previous.disabled = index === 0;
    next.disabled = end === rows.length;
  }
  previous.onclick = () => { index -= pageSize; render(); if (previous.disabled) next.focus(); };
  next.onclick = () => { index += pageSize; render(); if (next.disabled) previous.focus(); };
  render();
  return out;
}

export function partial(items, label) {
  return items ? el("p", `Partial details · ${count(items)} ${label} omitted by the report.`, "result-partial") : null;
}

export function appendParts(target, ...parts) {
  target.append(...parts.filter(Boolean));
}

function decimalUnits(value, scale) {
  const [whole, fraction = ""] = value.replace(/^-/, "").split(".");
  const units = BigInt(whole + fraction.padEnd(scale, "0"));
  return value.startsWith("-") ? -units : units;
}

export function retainedSummary(evidence) {
  if (evidence?.coverage !== "verified" || evidence.omitted_groups) return null;
  const known = evidence.by_group.filter(row => row.amount.state === "value").map(row => row.amount.value);
  const nullGroups = evidence.by_group.filter(row => row.amount.state === "null").length;
  if (!known.length || known.some(value => typeof value !== "string" || !/^-?\d+(?:\.\d+)?$/.test(value))) return null;
  const scale = Math.max(...known.map(value => (value.split(".")[1] ?? "").length));
  const total = known.reduce((sum, value) => sum + decimalUnits(value, scale), 0n);
  const digits = (total < 0n ? -total : total).toString().padStart(scale + 1, "0");
  const fixed = scale ? `${digits.slice(0, -scale)}.${digits.slice(-scale)}` : digits;
  return { value: total < 0n ? `-${fixed}` : fixed, nullGroups };
}

export function waterfall(reconciliation) {
  if (!reconciliation) return hint("Comparator reconciliation is unavailable for this report.");
  const changes = reconciliation.by_key;
  const amounts = [reconciliation.comparator_total, reconciliation.observed_total];
  const endpointValues = amounts.map(item => item?.state === "value" ? item.value : null);
  const printed = [...endpointValues, ...changes.map(row => row.delta)];
  if (!reconciliation.grouped_baseline_reconciled || !changes.length || changes.length > 12 ||
      printed.some(value => typeof value !== "string" || !/^-?\d+(?:\.\d+)?$/.test(value))) {
    return hint("See Contributions for reported totals and key differences. A complete waterfall requires numerical endpoints and up to 12 known key changes.");
  }
  const scale = Math.max(...printed.map(value => (value.split(".")[1] ?? "").length));
  const [start, end, ...deltas] = printed.map(value => decimalUnits(value, scale));
  let running = start;
  const ranges = [{ label: "Reference", from: 0n, to: start, text: endpointValues[0], tone: "reference" }];
  changes.forEach((row, index) => {
    const previous = running;
    running += deltas[index];
    ranges.push({ label: cell(row.key), from: previous, to: running, text: deltaText(row.delta),
      tone: deltas[index] > 0n ? "increase" : deltas[index] < 0n ? "decrease" : "reference" });
  });
  if (running !== end) return hint("Reported key changes do not sum to the observed total. See Contributions for the reconciliation details.");
  ranges.push({ label: "Observed", from: 0n, to: end, text: endpointValues[1], tone: "observed" });
  const endpoints = ranges.flatMap(item => [item.from, item.to]);
  const low = endpoints.reduce((a, b) => a < b ? a : b, 0n);
  const high = endpoints.reduce((a, b) => a > b ? a : b, 0n);
  const ratio = value => Number((value - low) * 10000n / (high - low || 1n)) / 100;
  const chart = el("div", undefined, "result-waterfall-chart");
  chart.tabIndex = 0;
  chart.setAttribute("role", "group");
  chart.setAttribute("aria-label", "Contribution changes from reference to observed total");
  for (const bar of ranges) {
    const column = el("div", undefined, "result-waterfall-column");
    const track = el("div", undefined, "result-waterfall-track");
    const mark = el("span", undefined, "result-waterfall-mark");
    const from = ratio(bar.from), to = ratio(bar.to);
    track.style.setProperty("--zero", `${ratio(0n)}%`);
    mark.style.bottom = `${Math.min(from, to)}%`;
    mark.style.height = `${Math.abs(to - from)}%`;
    mark.dataset.tone = bar.tone;
    track.append(mark);
    column.append(el("span", bar.text, "result-waterfall-value"), track, el("span", bar.label, "result-waterfall-label"));
    chart.append(column);
  }
  return chart;
}
