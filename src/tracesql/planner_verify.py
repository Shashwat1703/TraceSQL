"""Independently verify complete logical populations before assembling report evidence."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .native_metrics import Mismatch, contributions, totals
from .native_report import PredicateOutcomes, TableResult
from .native_snapshot import canonical
from .planner_limits import bound


@dataclass(frozen=True)
class VerifiedCheckpoint:
    stage: str
    result: TableResult
    key_index: int | None
    previous: VerifiedCheckpoint | None


def equal_result(actual, columns, rows, checkpoint):
    if actual.columns != columns:
        raise Mismatch(f"{checkpoint}: typed schema differs.")
    if Counter(actual.rows) != Counter(rows):
        raise Mismatch(f"{checkpoint}: typed row bag differs.")



@dataclass(frozen=True)
class MatchCounts:
    distribution: tuple[tuple[int, int], ...]
    # (business key, real partner rows, incoming rows with no partner)
    by_key: tuple[tuple[str | None, int, int], ...] | None
    left_null_join_rows: int
    right_null_join_rows: int


def reference_join(left, right, join, key_index, limits):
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
        bound(limits, "checkpoint_rows", len(combined) + count)
        combined.extend(row + match for match in (partners or ((padding,) if count else ())))
    by_key = None if key_index is None else tuple(
        (key, real[key], unmatched[key]) for key in sorted(real, key=canonical)
    )
    right_null = sum(row[join.right_column] is None for row in right.rows)
    return combined, MatchCounts(tuple(sorted(histogram.items())), by_key, left_null, right_null)


@dataclass(frozen=True)
class Aggregation:
    scope: str
    by_group: tuple[tuple[tuple, Decimal | None], ...]
    contribution_by_key_and_group: tuple[tuple[tuple, Decimal | None], ...] | None


def verify_scope(scope, materialized, executed, queries, output, limits):
    checkpoints, matches = [], {}
    key_index = scope.first.key_index

    def take(stage, expected, attribution, previous=None):
        query_id = scope.id, stage
        result = executed[query_id]
        columns = scope.columns if stage == "output" else queries[query_id].columns
        equal_result(result, columns, expected, query_id)
        current = VerifiedCheckpoint(stage, result, attribution, previous)
        checkpoints.append(current)
        return current

    def input_rows(source):
        return (executed[source.name, "output"].rows if source.cte else materialized[source.name].rows)

    current = take("source", input_rows(scope.first), key_index)
    for index, join in enumerate(scope.joins, start=1):
        right = take(f"right:{index}", input_rows(join.right), None)
        expected, matches[index] = reference_join(current.result, right.result, join, key_index, limits)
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

    if scope.grouped:
        current = VerifiedCheckpoint("pre_aggregation", current.result, key_index, current)
        checkpoints.append(current)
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
        aggregation = Aggregation(scope.id, tuple(sorted(grouped.items(), key=lambda item: canonical(item[0]))),
                                  by_key)
    equal_result(output, scope.columns, projected, (scope.id, "output"))
    expected_key = None
    if not scope.grouped and current.key_index is not None:
        positions = tuple(i for i, slot in enumerate(scope.projection) if slot == current.key_index)
        if len(positions) == 1:
            expected_key = positions[0]
    if scope.output_key_index != expected_key:
        raise Mismatch("The output key slot disagrees with the verified projection mapping.")
    if expected_key is not None:
        before = Counter(row[current.key_index] for row in current.result.rows)
        after = Counter(row[expected_key] for row in output.rows)
        if before != after:
            raise Mismatch("The projection changed business-key occurrences.")
    checkpoints.append(VerifiedCheckpoint("output", output, expected_key, current))
    return checkpoints, matches, predicate_outcomes, aggregation
