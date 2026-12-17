import { Decoration, EditorView, StateEffect, StateField, WidgetType, hoverTooltip } from "./vendor/workbench.js";
import { normalizedSource, sourceRange } from "./selection.js";

export const diagnosticLabels = {
  malformed_sql: "Malformed SQL",
  parser_failure: "Parser failure",
  unsupported_syntax: "Unsupported syntax",
};

const parserCodes = new Set(["parse_error", "token_error", "unmodeled_statement_boundary"]);

export function diagnosticKind(gap) {
  if (gap.category === "malformed_sql" || gap.category === "parser_failure") return gap.category;
  if (parserCodes.has(gap.code)) return "parser_failure";
  if (gap.code === "unsupported_statement") return "unsupported_syntax";
  return null;
}

export function reportDiagnostics(report) {
  const entries = [...(report.gaps ?? []).map(gap => [gap, null]),
    ...(report.statements ?? []).flatMap(statement => statement.gaps.map(gap => [gap, statement.id]))];
  const unique = new Map();
  for (const [gap, owner] of entries) {
    const kind = diagnosticKind(gap);
    if (!kind) continue;
    const diagnostic = { kind, statementId: gap.statement_id ?? owner, code: gap.diagnostic_code ?? gap.code,
      detail: gap.detail, guidance: gap.guidance, fragment: gap.fragment };
    unique.set(JSON.stringify(diagnostic), diagnostic);
  }
  return [...unique.values()];
}

export function diagnosticRange(buffer, { fragment, kind }, { raw = false } = {}) {
  if (!fragment || kind === "unsupported_syntax") return null;
  const { precision } = fragment;
  if (!["exact_token", "insertion_boundary", "statement"].includes(precision)) return null;
  const insertion = precision === "insertion_boundary";
  if (insertion && fragment.start !== fragment.end) return null;
  const range = sourceRange(buffer, fragment, { allowEmpty: insertion, raw });
  if (!range) return null;
  const bom = Number(!raw && buffer.startsWith("\uFEFF"));
  return { from: range.start + bom, to: range.end + bom, precision };
}

export async function matchesSource(buffer, digest, { raw = false } = {}) {
  if (!digest || !globalThis.crypto?.subtle) return false;
  const bytes = new TextEncoder().encode(raw ? buffer : normalizedSource(buffer));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("") === digest;
}

function diagnosticMessage(diagnostic) {
  return [diagnosticLabels[diagnostic.kind], diagnostic.detail, diagnostic.guidance].filter(Boolean).join(" · ");
}

class InsertionMarker extends WidgetType {
  constructor(message) {
    super();
    this.message = message;
  }
  eq(other) { return this.message === other.message; }
  toDOM(view) {
    const marker = view.dom.ownerDocument.createElement("span");
    marker.className = "sql-diagnostic-insertion";
    marker.title = this.message;
    marker.setAttribute("aria-hidden", "true");
    return marker;
  }
}

export const setSqlDiagnostics = StateEffect.define();
const diagnosticField = StateField.define({
  create: () => [],
  update(marks, transaction) {
    const set = transaction.effects.find(effect => effect.is(setSqlDiagnostics));
    return transaction.docChanged ? [] : set ? set.value : marks;
  },
  provide: field => EditorView.decorations.from(field, marks => Decoration.set(marks.map(({ from, to, diagnostic }) =>
    (from === to ? Decoration.widget({ widget: new InsertionMarker(diagnosticMessage(diagnostic)), side: 1 }) :
      Decoration.mark({ class: "sql-diagnostic-token" })).range(from, to)), true)),
});

export const sqlDiagnostics = [diagnosticField, hoverTooltip((view, position, side) => {
  const mark = view.state.field(diagnosticField).find(({ from, to }) =>
    from !== to && position >= from && position <= to &&
    !(position === from && side < 0) && !(position === to && side > 0));
  if (!mark) return null;
  return { pos: mark.from, end: mark.to, above: true, create() {
    const dom = view.dom.ownerDocument.createElement("div");
    dom.className = "sql-diagnostic-tooltip";
    dom.setAttribute("role", "tooltip");
    dom.textContent = diagnosticMessage(mark.diagnostic);
    return { dom };
  } };
}, { hideOnChange: true, hideOn: transaction => transaction.effects.some(effect => effect.is(setSqlDiagnostics)) })];
