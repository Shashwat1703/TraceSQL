import { el, miniTable, words } from "./static-report.js";

const relationshipLabels = { reads_relation: "Source Table", reads_scope: "Query Reference",
  uses_subquery: "Subquery", uses_set_operand: "Set Operation Branch",
  correlates_to: "Correlated Reference", unresolved_input: "Unresolved Input" };

export function dependencyTable(model, search, option) {
  const query = search.trim().toLowerCase();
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
  return result;
}
