"""Reconcile typed sibling result sets with the untouched baseline."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .native_report import (
    Amount, Checkpoint, ComparatorProvenance, ContributionChange, Group, JoinMatches,
    KeyCount, KeyFlow, KeyMatches, MatchFrequency, Population, Reconciliation, TableResult,
)
from .native_snapshot import Rejected, canonical, fingerprint, typed_value


class Mismatch(RuntimeError):
    """A diagnostic result did not independently reproduce the baseline or a checkpoint."""


@dataclass(frozen=True)
class ReferenceContribution:
    key: str | None
    group: Group
    value: Decimal | None


@dataclass(frozen=True)
class Comparator:
    label: str
    source_id: str
    rows: tuple[ReferenceContribution, ...]


def validate_comparator(comparator, plan):
    if comparator is None:
        return None
    if plan.shape != "grouped_sum":
        raise Rejected("Contribution comparators require a grouped SUM.")
    if not comparator.label.strip() or not comparator.source_id.strip():
        raise Rejected("Name the comparator and its source.")
    groups, measure = plan.field_types[:-1], plan.field_types[-1]
    # Comparator totals may already represent a rolled-up business key.
    total_type = "DECIMAL(38," + measure.split(",")[1]
    result = []
    for item in comparator.rows:
        if len(item.group) != len(groups):
            raise Rejected("Comparator group fields must match the query's group fields.")
        result.append(ReferenceContribution(
            typed_value(item.key, "VARCHAR"),
            tuple(typed_value(value, kind) for value, kind in zip(item.group, groups)),
            typed_value(item.value, total_type),
        ))
    return Comparator(comparator.label, comparator.source_id, tuple(result))


def key_frequencies(rows):
    return Counter(row[0] for row in rows)


def population(counts):
    repeats = tuple(KeyCount(key, counts[key]) for key in sorted(k for k in counts if k is not None)
                    if counts[key] > 1)
    return Population(sum(counts.values()), len(counts) - int(None in counts), counts[None], repeats)


def check_key_flow(incoming, before, output):
    counts = tuple(map(key_frequencies, (incoming, before, output)))
    left, joined, retained = counts
    if set(joined) - set(left) or retained - joined:
        raise Mismatch("Checkpoint keys do not reconcile to their input.")
    flow = []
    for key in sorted(left, key=canonical):
        stage = None
        if key is not None:
            if not joined[key]:
                stage = "join"
            elif not retained[key]:
                stage = "where"
        flow.append(KeyFlow(key, left[key], joined[key], retained[key], stage))
    checkpoints = tuple(Checkpoint(name, population(value)) for name, value in
                        zip(("input", "before_filter", "output"), counts))
    return checkpoints, tuple(flow)


def count_matches(kind, right_relation, incoming, right, partners, before):
    right_keys = key_frequencies(right)
    distribution = Counter()
    matched = Counter()
    unmatched = Counter()
    expected_joined = Counter()
    for key, value in incoming:
        count = right_keys[value] if value is not None else 0
        distribution[count] += 1
        matched[key] += count
        unmatched[key] += count == 0
        rows = max(1, count) if kind == "left" else count
        if rows:
            expected_joined[key] += rows

    expected_flags = Counter({
        (key, is_match): count
        for is_match, totals in ((True, matched), (False, unmatched))
        for key, count in totals.items() if count
    })
    if expected_flags != Counter(partners) or expected_joined != key_frequencies(before):
        raise Mismatch("Join partners or join-stage key counts do not reconcile.")
    return JoinMatches(
        kind, right_relation, len(right), right_keys[None],
        tuple(MatchFrequency(number, distribution[number]) for number in sorted(distribution)),
        tuple(KeyMatches(key, matched[key], unmatched[key]) for key in sorted(matched, key=canonical)),
    )


def contributions(rows):
    return tuple(ReferenceContribution(row[0], row[1:-1], row[-1]) for row in rows)


def totals(rows, bucket):
    result = {}
    for row in rows:
        key = bucket(row)
        previous = result.setdefault(key, None)
        if row.value is not None:
            result[key] = row.value if previous is None else previous + row.value
    return result


def amount(values, key):
    if key not in values:
        return Amount("absent", None)
    value = values[key]
    return Amount("null" if value is None else "value", value)


def delta(before, after):
    if before.state == "null" or after.state == "null":
        return None
    return (after.value if after.value is not None else Decimal(0)) - (
        before.value if before.value is not None else Decimal(0)
    )


def changes(reference, observed, dimensions, bucket):
    previous = totals(reference, bucket)
    current = totals(observed, bucket)
    result = []
    for item in sorted(previous.keys() | current.keys(), key=canonical):
        before, after = amount(previous, item), amount(current, item)
        key, group = dimensions(item)
        result.append(ContributionChange(key, group, before, after, delta(before, after)))
    return tuple(result)


def reconcile(baseline: TableResult, pre_filter, retained, comparator, snapshot_id):
    observed = contributions(retained)
    reference = comparator.rows if comparator is not None else contributions(pre_filter)
    if comparator is None:
        kind, label, source = "before_filter", "Pre-WHERE population", snapshot_id
    else:
        kind, label, source = "supplied", comparator.label, comparator.source_id
    provenance = ComparatorProvenance(
        kind, label, source, fingerprint((kind, label, source), ((r.key, r.group, r.value) for r in reference)),
        len(reference),
    )
    with localcontext() as context:
        # DuckDB DECIMAL has at most 38 digits. Leave room for sums across buckets.
        context.prec = 100
        rolled_up = totals(observed, lambda row: row.group)
        if Counter((*group, value) for group, value in rolled_up.items()) != Counter(baseline.rows):
            raise Mismatch("Grouped contributions do not reproduce the original result.")
        by_key = changes(reference, observed, lambda key: (key, None), lambda row: row.key)
        by_group = changes(reference, observed, lambda group: (None, group), lambda row: row.group)
        by_both = changes(reference, observed, lambda item: item, lambda row: (row.key, row.group))
        before = amount(totals(reference, lambda row: None), None)
        after = amount(totals(observed, lambda row: None), None)
        net = delta(before, after)
        known_change = sum((entry.delta for entry in by_group if entry.delta is not None), Decimal(0))
        return Reconciliation(
            provenance, by_key, by_group, by_both, before, after, net, known_change,
            sum(entry.delta is None for entry in by_group), None if net is None else net - known_change,
            True,
        )
