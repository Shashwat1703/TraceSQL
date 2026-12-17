const selections = new WeakMap();

// Consumers in the editor, graph and evidence panels share one selection per workbench.
export function createSelection(workbench) {
  if (selections.has(workbench)) return selections.get(workbench);
  let current = null;
  const selection = {
    get current() { return current; },
    set(value) {
      current = value && Object.freeze({ kind: value.kind, id: value.id, scopeId: value.scopeId,
        navigate: value.navigate });
      workbench.dispatchEvent(new CustomEvent("tracesql:selectionchange", { detail: current }));
    },
  };
  selections.set(workbench, selection);
  return selection;
}

// Returns half-open UTF-16 offsets in the normalized buffer, or null for an unverified excerpt.
export const normalizedSource = buffer => buffer.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");

export function sourceRange(buffer, fragment, { allowEmpty = false, raw = false } = {}) {
  if (!fragment || !Number.isInteger(fragment.start) || !Number.isInteger(fragment.end)) return null;
  const normalized = raw ? buffer : normalizedSource(buffer);
  const points = Array.from(normalized);
  const { start, end, sql } = fragment;
  if (start < 0 || end < start || (!allowEmpty && end === start) || end > points.length) return null;
  if (points.slice(start, end).join("") !== sql) return null;
  return { start: points.slice(0, start).join("").length, end: points.slice(0, end).join("").length };
}
