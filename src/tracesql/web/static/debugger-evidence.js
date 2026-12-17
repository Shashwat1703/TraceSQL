/** Presentation of the versioned evidence. A missing checkpoint keeps unknown counts. */
const stageLabels = {
  source: "Source input", right: "Right input", join: "JOIN", where: "WHERE",
  pre_aggregation: "Before aggregation", output: "Output",
};

export function comparableCount(before, after) {
  return before == null || after == null ? null : after - before;
}

export function debuggerEvidence(report) {
  const native = report.native;
  const generalized = report.schema_version === "1.3";
  const baseline = native?.baseline ?? report.baseline;
  const baselineRows = report.baseline_rows ?? baseline?.rows.length;
  const snapshot = native?.snapshot ?? report.snapshot;
  const baselineStatus = native?.baseline_preserved === true ? "verified" :
    native?.baseline_preserved === false ? "failed" : report.baseline_verification ?? "not_assessed";
  const scopes = new Map((report.scopes ?? []).map(scope => [scope.id, scope]));
  const inputs = new Map((snapshot?.inputs ?? []).map(source => [`relation:${source.relation}`, source]));
  const queries = native?.diagnostic_sql ?? report.diagnostic_sql ?? [];
  const rows = generalized ? generalizedStages(report, scopes) : nativeStages(native, baselineRows);
  const stages = new Map(rows.map(stage => [stage.id, stage]));
  const { nodes, edges, mapping } = scopeGraph(scopes, stages, inputs, report.source_relations ?? []);
  return {
    report, native, generalized, baseline, baselineRows, baselineStatus, snapshot, scopes, inputs,
    nodes, edges, mapping, stages, rows, queries,
    sourceRows: inputs.size ? [...inputs.values()].reduce((total, source) => total + source.rows, 0) : null,
    defaultStage: rows.find(stage => stage.matches)?.id ?? rows.find(stage => stage.predicate)?.id ??
      rows.find(stage => stage.verified)?.id ?? rows[0]?.id,
  };
}

function generalizedStages(report, scopes) {
  const plan = report.checkpoint_plan ?? [];
  const evidence = new Map((report.checkpoints ?? []).map(check => [check.id, check]));
  const specs = new Map(plan.map(stage => [stage.id, stage]));
  const relations = new Map((report.source_relations ?? []).map(source => [source.id, source.name]));
  return plan.map(step => {
    const check = evidence.get(step.id);
    const [kind, ordinal] = step.stage.split(":");
    const parent = step.requires[0];
    const before = evidence.get(parent);
    const isGroup = kind === "output" && specs.get(parent)?.stage === "pre_aggregation";
    const matches = check?.matches;
    const right = matches ? scopes.get(step.scope_id)?.inputs[Number(ordinal)] : null;
    const rightName = scopes.get(right?.target_id)?.name ?? relations.get(right?.target_id);
    return {
      id: step.id, scopeId: step.scope_id, scope: scopes.get(step.scope_id)?.name ?? "Final query",
      operation: matches ? `${matches.kind.toUpperCase()} JOIN ${ordinal}` :
        isGroup ? "GROUP BY / SUM" : ordinal ? `${stageLabels[kind]} ${ordinal}` : stageLabels[kind],
      kind, group: isGroup, verified: Boolean(check), inRows: before?.rows, outRows: check?.rows,
      distinctBefore: before?.business_key?.distinct_non_null, distinctAfter: check?.business_key?.distinct_non_null,
      keys: check?.business_key, predicate: check?.predicate, columns: check?.columns,
      matches: matches ? {
        ...matches, rightRows: evidence.get(matches.right_input)?.rows,
        rightLabel: rightName && right.alias !== rightName ? `${rightName} · alias ${right.alias}` : rightName,
        by_key: matches.by_key?.map(([key, partner_matches, unmatched_input_rows]) =>
          ({ key, partner_matches, unmatched_input_rows })),
      } : null,
    };
  });
}

function nativeStages(native, baselineRows) {
  if (!native) return [];
  const names = {
    input: ["Source Population", "source"],
    before_filter: [native.join_matches ? `${native.join_matches.kind.toUpperCase()} JOIN` : "Before WHERE",
      native.join_matches ? "join" : "source"],
    output: [native.where ? "After WHERE" : native.shape === "grouped_sum" ? "Before Aggregation" : "Projected Rows",
      native.where ? "where" : "output"],
  };
  const rows = native.checkpoints.map(({ id, population }, index, checkpoints) => {
    const [operation, kind] = names[id] ?? [id, id];
    const previous = checkpoints[index - 1]?.population;
    const matches = kind === "join" ? native.join_matches : null;
    const beforeKey = index === 1 ? "input_rows" : "before_filter_rows";
    const afterKey = ["input_rows", "before_filter_rows", "output_rows"][index];
    return {
      id, scopeId: "query", scope: "Final query", operation, kind, verified: true,
      inRows: previous?.rows, outRows: population.rows,
      distinctBefore: previous?.distinct_non_null_keys, distinctAfter: population.distinct_non_null_keys,
      keys: {
        column: native.business_key, distinct_non_null: population.distinct_non_null_keys,
        null_rows: population.null_key_rows, repeated_non_null: population.repeated_keys.length,
        observations: native.key_flow.map(row => ({
          key: row.key, before: index ? row[beforeKey] : null, after: row[afterKey],
          delta: comparableCount(index ? row[beforeKey] : null, row[afterKey]),
        })),
        omitted: 0,
      },
      predicate: id === "output" ? native.where : null,
      matches: matches ? {
        ...matches, rightRows: matches.right_rows,
        distribution: matches.distribution.map(bin => [bin.partners_per_input_row, bin.input_rows]),
        right_null_join_rows: matches.right_null_join_keys,
      } : null,
    };
  });
  return [...rows, {
    id: "baseline", scopeId: "query", scope: "Final query", operation: "Final Result", kind: "output",
    group: native.shape === "grouped_sum", verified: native.baseline_preserved, inRows: rows.at(-1)?.outRows,
    outRows: baselineRows, columns: native.baseline.columns,
  }];
}

function scopeGraph(scopes, stages, inputs, sourceRelations) {
  const nodes = [], edges = [], mapping = new Map();
  const relations = new Map(sourceRelations.map(source => [source.id, source.name]));
  const stageGroups = Map.groupBy(stages.values(), stage => stage.scopeId);
  for (const scope of scopes.values()) {
    const group = stageGroups.get(scope.id) ?? [];
    const representative = group.find(stage => stage.matches) ?? group.find(stage => stage.predicate) ??
      group.find(stage => stage.kind === "output");
    const output = group.find(stage => stage.id === `${scope.id}/output`);
    const delta = representative && comparableCount(representative.inRows, representative.outRows);
    const count = representative?.outRows;
    const change = delta == null || delta === 0 ? "" : ` · ${delta > 0 ? "+" : ""}${delta}`;
    if (representative) mapping.set(scope.id, representative.id);
    nodes.push({
      id: scope.id, label: scope.name ?? "Final query", type: scope.name ? "scope" : "root",
      tone: delta > 0 ? "increase" : delta < 0 ? "decrease" : scope.coverage === "verified" ? "verified" : "unavailable",
      description: scope.coverage === "unused" ? "Unused CTE" : count == null ? "Detail unavailable" :
        `${representative.operation} · ${count} ${representative.group ? "groups" : "rows"}${change}`,
    });
    for (const [index, source] of scope.inputs.entries()) {
      if (scopes.has(source.target_id) || relations.has(source.target_id) || inputs.has(source.target_id)) {
        edges.push({ source_id: source.target_id, target_id: scope.id, kind: "reads_relation" });
      }
      if (!mapping.has(source.target_id) && !scopes.has(source.target_id) && output?.verified) {
        const inputStage = group.find(stage => stage.id === `${scope.id}/${index ? `right:${index}` : "source"}`);
        if (inputStage) mapping.set(source.target_id, inputStage.id);
      }
    }
  }
  for (const [id, label] of relations) {
    const count = inputs.get(id)?.rows;
    nodes.unshift({ id, label, type: "relation", description: count == null ? "Source relation" : `${count} source rows` });
  }
  // A budget-reduced report can omit source relations. Draw only edges with both endpoints present.
  const ids = new Set(nodes.map(node => node.id));
  return { nodes, edges: edges.filter(edge => ids.has(edge.source_id) && ids.has(edge.target_id)), mapping };
}
