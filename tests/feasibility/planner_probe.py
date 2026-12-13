"""Generate, execute and verify isolated logical checkpoints on a synthetic snapshot."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
from time import perf_counter

import duckdb

from tests.feasibility.planner_binding import MAX_COLUMNS, OUTPUT, Plan, QueryScope, SourceKey, bind
from tracesql.native_metrics import Mismatch, contributions, population, totals
from tracesql.native_report import Column, Population, PredicateOutcomes, SnapshotProvenance, TableResult
from tracesql.native_snapshot import (
    Snapshot, canonical, identifier, materialize, typed_value, validate_snapshot,
)
from tracesql.native_sql import Unsupported, require


MAX_SIBLINGS = 48
MAX_ROWS = 2_000
MAX_RETAINED_ROWS = 12_000


@dataclass(frozen=True)
class Query:
    scope: str
    stage: str
    sql: str
    columns: tuple[Column, ...]
    ctes: tuple[str, ...] = ()

    @property
    def id(self):
        return self.scope, self.stage


def prefix_columns(inputs):
    return tuple(Column(f"{source.alias}.{col.name}", col.logical_type) for source in inputs for col in source.columns)


def prefix_projection(inputs):
    return ", ".join(
        f"{identifier(source.alias)}.{identifier(col.name)} AS {identifier(f'{source.alias}.{col.name}')}"
        for source in inputs for col in source.columns
    )


def generate(plan: Plan) -> tuple[Query, ...]:
    queries = []
    definition = dict(plan.cte_definitions)
    bound = {item.id: item for item in plan.scopes}

    def dependencies(inputs):
        return {name for source in inputs if source.cte for name in (*bound[source.name].ancestors, source.name)}

    for scope in plan.scopes:
        if scope.id not in plan.active or scope.gaps:
            continue
        scope_id = scope.id
        def add(stage, text, columns, needed):
            ctes = tuple(name for name in definition if name in needed)
            prefix = "WITH " + ", ".join(definition[name] for name in ctes) + " " if ctes else ""
            queries.append(Query(scope_id, stage, prefix + text, columns, ctes))

        inputs = scope.inputs
        clauses = f"FROM {scope.first.sql}"
        initial = inputs[:1]
        add("source", f"SELECT {prefix_projection(initial)} {clauses}", prefix_columns(initial), dependencies(initial))
        for i, join in enumerate(scope.joins, start=1):
            right = (join.right,)
            add(f"right:{i}", f"SELECT {prefix_projection(right)} FROM {join.right.sql}",
                prefix_columns(right), dependencies(right))
            clauses += f" {join.sql}"
            included = inputs[:i + 1]
            add(f"join:{i}", f"SELECT {prefix_projection(included)} {clauses}",
                prefix_columns(included), dependencies(included))
        if scope.predicate:
            add("where", f"SELECT {prefix_projection(inputs)} {clauses} {scope.predicate.sql}",
                prefix_columns(inputs), dependencies(inputs))
        if scope_id != OUTPUT:
            add("output", f"SELECT * FROM {identifier(scope_id)}", scope.columns, (*scope.ancestors, scope_id))
    require(len(queries) <= MAX_SIBLINGS, "Diagnostic query count limit exceeded.")
    return tuple(queries)


def equal_result(actual, columns, rows, checkpoint):
    if actual.columns != columns:
        raise Mismatch(f"{checkpoint}: typed schema differs.")
    if Counter(actual.rows) != Counter(rows):
        raise Mismatch(f"{checkpoint}: typed row bag differs.")


@dataclass(frozen=True)
class Grain:
    columns: tuple[str, ...]
    null_policy: str = "reject"
    reference: tuple[tuple, ...] | None = None


@dataclass(frozen=True)
class GrainResult:
    outcome: str
    null_policy: str
    missing_columns: tuple[str, ...]
    duplicates: tuple[tuple[tuple, int], ...]
    null_combinations: tuple[tuple[tuple, int], ...]
    additional_group_dimensions: tuple[str, ...] | None
    missing_group_dimensions: tuple[str, ...] | None
    absent_from_output: tuple[tuple, ...] | None
    absent_from_reference: tuple[tuple, ...] | None


def assess_grain(grain: Grain, baseline: TableResult, scope: QueryScope):
    requested = tuple(name.lower() for name in grain.columns)
    require(requested and all(requested) and len(set(requested)) == len(requested)
            and grain.null_policy in {"reject", "equal"}, "Declare distinct grain columns and a valid NULL policy.")
    index = {col.name.lower(): i for i, col in enumerate(baseline.columns)}
    missing = tuple(name for name in grain.columns if name.lower() not in index)
    groups = tuple(col.name for col in scope.columns[:-1]) if scope.grouped else None
    extra_groups = missing_groups = None
    if groups is not None:
        extra_groups = tuple(name for name in groups if name.lower() not in requested)
        missing_groups = tuple(name for name in grain.columns if name.lower() not in {col.lower() for col in groups})
    if missing:
        return GrainResult("missing_columns", grain.null_policy, missing, (), (), extra_groups, missing_groups,
                           None, None)
    slots = tuple(index[name] for name in requested)
    counts = Counter(tuple(row[i] for i in slots) for row in baseline.rows)
    by_key = sorted(counts.items(), key=lambda item: canonical(item[0]))
    duplicates = tuple((key, count) for key, count in by_key if count > 1)
    nulls = tuple((key, count) for key, count in by_key if None in key)
    absent = unexpected = None
    if grain.reference is not None:
        require(len(grain.reference) <= MAX_ROWS, "Grain reference exceeds the row limit.")
        require(all(len(row) == len(slots) for row in grain.reference), "Reference rows must match declared grain.")
        reference = {
            tuple(typed_value(value, baseline.columns[i].logical_type) for i, value in zip(slots, row, strict=True))
            for row in grain.reference
        }
        absent = tuple(sorted(reference - counts.keys(), key=canonical))
        unexpected = tuple(sorted(counts.keys() - reference, key=canonical))
    if duplicates or (nulls and grain.null_policy == "reject"):
        outcome = "violated"
    elif absent or unexpected:
        outcome = "reference_mismatch"
    else:
        outcome = "satisfied"
    return GrainResult(outcome, grain.null_policy, (), duplicates, nulls, extra_groups, missing_groups, absent,
                       unexpected)


@dataclass(frozen=True)
class KeyChanges:
    eliminated: tuple[str, ...]
    newly_repeated: tuple[str, ...]
    previously_repeated: tuple[str, ...]


@dataclass(frozen=True)
class Checkpoint:
    scope: str
    stage: str
    result: TableResult
    key_column: str | None
    key_counts: tuple[tuple[str | None, int], ...] | None
    population: Population | None
    changes: KeyChanges | None

    @property
    def attribution(self):
        return "unavailable" if self.key_column is None else "business_key_buckets"


def checkpoint(scope, stage, result, key_index, previous=None):
    if key_index is None:
        return Checkpoint(scope, stage, result, None, None, None, None)
    counts = Counter(row[key_index] for row in result.rows)
    changes = None
    if previous is not None and previous.key_counts is not None:
        before = dict(previous.key_counts)
        changes = KeyChanges(
            tuple(sorted(key for key in before if key is not None and key not in counts)),
            tuple(sorted(key for key in counts if key is not None and before.get(key, 0) <= 1 < counts[key])),
            tuple(sorted(key for key in before if key is not None and before[key] > 1)),
        )
    return Checkpoint(scope, stage, result, result.columns[key_index].name,
                      tuple(sorted(counts.items(), key=lambda item: canonical(item[0]))), population(counts), changes)


@dataclass(frozen=True)
class MatchCounts:
    distribution: tuple[tuple[int, int], ...]
    # (business key, real partner rows, incoming rows with no partner)
    by_key: tuple[tuple[str | None, int, int], ...] | None
    left_null_join_rows: int
    right_null_join_rows: int


def reference_join(left, right, join, key_index):
    matches = defaultdict(list)
    for row in right.rows:
        if row[join.right_column] is not None:
            matches[row[join.right_column]].append(row)
    histogram = Counter()
    real, unmatched = Counter(), Counter()
    left_null = 0
    combined = []
    padding = (None,) * len(right.columns)
    for row in left.rows:
        value = row[join.left_column]
        partners = matches.get(value, ())
        left_null += value is None
        histogram[len(partners)] += 1
        if key_index is not None:
            real[row[key_index]] += len(partners)
            unmatched[row[key_index]] += not partners
        count = len(partners) or int(join.kind == "left")
        if len(combined) + count > MAX_ROWS:
            raise Mismatch("Reconstructed join exceeds the checkpoint row limit.")
        combined.extend(row + match for match in (partners or ((padding,) if count else ())))
    by_key = None if key_index is None else tuple(
        (key, real[key], unmatched[key]) for key in sorted(real, key=canonical)
    )
    right_null = sum(row[join.right_column] is None for row in right.rows)
    return combined, MatchCounts(tuple(sorted(histogram.items())), by_key, left_null, right_null)


@dataclass(frozen=True)
class Aggregation:
    scope: str
    contribution_by_key_and_group: tuple[tuple[tuple, Decimal | None], ...] | None


def verify_scope(scope, materialized, executed, queries, output):
    checkpoints, matches = [], {}
    key_index = scope.first.key_index

    def take(stage, expected, attribution, previous=None):
        query_id = scope.id, stage
        result = executed[query_id]
        columns = scope.columns if stage == "output" else queries[query_id].columns
        equal_result(result, columns, expected, query_id)
        current = checkpoint(scope.id, stage, result, attribution, previous)
        checkpoints.append(current)
        return current

    def input_rows(source):
        return (executed[source.name, "output"].rows if source.cte else materialized[source.name].rows)

    current = take("source", input_rows(scope.first), key_index)
    for index, join in enumerate(scope.joins, start=1):
        right = take(f"right:{index}", input_rows(join.right), None)
        expected, matches[index] = reference_join(current.result, right.result, join, key_index)
        current = take(f"join:{index}", expected, key_index, current)
    predicate_outcomes = None
    if scope.predicate:
        predicate = scope.predicate
        outcomes = Counter()
        survivors = []
        for row in current.result.rows:
            value = row[predicate.column]
            verdict = None if value is None else value == predicate.value
            outcomes[verdict] += 1
            if verdict is True:
                survivors.append(row)
        predicate_outcomes = PredicateOutcomes(outcomes[True], outcomes[False], outcomes[None])
        current = take("where", survivors, key_index, current)

    projected = tuple(tuple(row[i] for i in scope.projection) for row in current.result.rows)
    aggregation = None
    if scope.grouped:
        data = contributions((
            (None if key_index is None else row[key_index], *values)
            for row, values in zip(current.result.rows, projected, strict=True)
        ))
        with localcontext() as context:
            context.prec = 100
            grouped = totals(data, lambda row: row.group)
            by_key = None if key_index is None else tuple(sorted(
                totals(data, lambda row: (row.key, row.group)).items(), key=lambda item: canonical(item[0])
            ))
        projected = tuple((*group, amount) for group, amount in grouped.items())
        aggregation = Aggregation(scope.id, by_key)
    equal_result(output, scope.columns, projected, (scope.id, "output"))
    checkpoints.append(checkpoint(scope.id, "output", output, scope.output_key_index, current))
    return checkpoints, matches, predicate_outcomes, aggregation


@dataclass(frozen=True)
class Observation:
    plan: Plan
    snapshot: SnapshotProvenance
    source_key: SourceKey | None
    coverage: str
    baseline: TableResult
    queries: tuple[Query, ...]
    checkpoints: tuple[Checkpoint, ...]
    matches: dict[tuple[str, int], MatchCounts]
    predicates: dict[str, PredicateOutcomes]
    aggregations: tuple[Aggregation, ...]
    grain: GrainResult | None
    timings_ms: dict[tuple[str, str], float]
    profile: str = "t010-d-duckdb-experiment-1"


def investigate(sql: str, snapshot: Snapshot, source_key: SourceKey | None = None, grain: Grain | None = None):
    """Run an unchanged baseline twice and return evidence only after successful verification."""
    require(len(snapshot.relations) <= 8 and sum(len(rel.rows) for rel in snapshot.relations) <= 1_000,
            "Synthetic source limit exceeded (8 relations, 1000 rows).")
    relations, provenance = validate_snapshot(snapshot)
    require(all(len(relation.columns) <= MAX_COLUMNS and all(
        not isinstance(value, str) or len(value) <= 1_024 for row in relation.rows for value in row
    ) for relation in relations), "Synthetic source width or text cell limit exceeded.")
    plan = bind(sql, relations, source_key)
    queries = generate(plan)
    timings = {}
    retained = 0

    def read(connection, statement, item):
        nonlocal retained
        start = perf_counter()
        cursor = connection.execute(statement)
        columns = tuple(Column(name, str(kind)) for name, kind, *_ in cursor.description)
        rows = tuple(cursor.fetchmany(MAX_ROWS + 1))
        timings[item] = (perf_counter() - start) * 1000
        retained += len(rows)
        if len(rows) > MAX_ROWS or retained > MAX_RETAINED_ROWS:
            raise Unsupported("Checkpoint or cumulative fetched-row limit exceeded.")
        return TableResult(columns, rows)

    with duckdb.connect(":memory:", config={"threads": "1", "enable_external_access": "false"}) as connection:
        materialize(connection, relations)
        connection.execute("BEGIN TRANSACTION READ ONLY")
        materialized = {}
        for relation in relations:
            result = read(connection, f"SELECT * FROM {identifier(relation.name)}", (relation.name, "registered"))
            equal_result(result, relation.columns, relation.rows, relation.name)
            materialized[relation.name] = result
        statements = connection.extract_statements(sql)
        require(len(statements) == 1 and statements[0].type == duckdb.StatementType.SELECT,
                "DuckDB did not recognize a single SELECT.")
        baseline = read(connection, sql, (OUTPUT, "baseline:before"))
        if baseline.columns != plan.scopes[-1].columns:
            raise Mismatch("Baseline does not have the bound output schema.")
        executed = {query.id: read(connection, query.sql, query.id) for query in queries}
        after = read(connection, sql, (OUTPUT, "baseline:after"))
        equal_result(after, baseline.columns, baseline.rows, "baseline stability")

    checkpoints, matches, predicates, aggregations = [], {}, {}, []
    by_id = {query.id: query for query in queries}
    for scope in plan.scopes:
        if scope.id not in plan.active or scope.gaps:
            continue
        output = baseline if scope.id == OUTPUT else executed[scope.id, "output"]
        scope_checks, scope_joins, where, rollup = verify_scope(scope, materialized, executed, by_id, output)
        checkpoints.extend(scope_checks)
        matches.update({(scope.id, ordinal): summary for ordinal, summary in scope_joins.items()})
        if where is not None:
            predicates[scope.id] = where
        if rollup:
            aggregations.append(rollup)
    grain_result = assess_grain(grain, baseline, plan.scopes[-1]) if grain else None
    status = "complete"
    if any(scope.gaps and scope.id in plan.active for scope in plan.scopes):
        status = "partial" if checkpoints else "unsupported"
    return Observation(plan, provenance, source_key, status, baseline, queries, tuple(checkpoints), matches, predicates,
                       tuple(aggregations), grain_result, timings)
