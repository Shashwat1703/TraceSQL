"""Validate a caller-declared grain against the verified, typed result."""

from collections import Counter
from dataclasses import dataclass, field, replace

from .native_report import Column, Value
from .native_snapshot import Rejected, canonical, fingerprint, type_spec, typed_value
from .planner_limits import PlannerLimits, bound
from .planner_sql import identifier_key

Combination = tuple[Value, ...]


@dataclass(frozen=True)
class GrainReference:
    source_id: str
    population: str
    rows: tuple[Combination, ...]
    logical_types: tuple[str, ...] = field(kw_only=True)


@dataclass(frozen=True)
class Grain:
    columns: tuple[str, ...]
    null_policy: str = "reject"
    reference: GrainReference | None = None


@dataclass(frozen=True)
class GrainProvenance:
    source_id: str
    population: str
    sha256: str
    supplied_rows: int
    logical_types: tuple[str, ...]


@dataclass(frozen=True)
class GrainResult:
    outcome: str
    columns: tuple[str, ...]
    null_policy: str
    missing_columns: tuple[str, ...]
    additional_group_dimensions: tuple[str, ...] | None
    missing_group_dimensions: tuple[str, ...] | None
    duplicates: tuple[tuple[Combination, int], ...] = ()
    null_combinations: tuple[tuple[Combination, int], ...] = ()
    reference: GrainProvenance | None = None
    reference_rows: tuple[Combination, ...] | None = None
    absent_from_output: tuple[Combination, ...] | None = None
    absent_from_reference: tuple[Combination, ...] | None = None
    omissions: tuple[tuple[str, int], ...] = ()


def validate_grain(grain: Grain, limits: PlannerLimits) -> None:
    bound(limits, "columns", len(grain.columns))
    if (not grain.columns or any(not isinstance(name, str) or not name.strip() for name in grain.columns)
            or len(set(map(identifier_key, grain.columns))) != len(grain.columns)
            or grain.null_policy not in {"reject", "equal"}):
        raise Rejected("Declare distinct grain column names and a NULL policy of reject or equal.")
    for name in grain.columns:
        bound(limits, "text_chars", len(name))
    ref = grain.reference
    if ref is None:
        return
    if not isinstance(ref.source_id, str) or not ref.source_id.strip() or (
        not isinstance(ref.population, str) or not ref.population.strip()
    ):
        raise Rejected("Name the grain reference source and population.")
    bound(limits, "text_chars", max(len(ref.source_id), len(ref.population)))
    bound(limits, "checkpoint_rows", len(ref.rows))
    if not isinstance(ref.logical_types, (tuple, list)) or len(ref.logical_types) != len(grain.columns):
        raise Rejected("Declare one grain reference logical type per grain column.")
    for kind in ref.logical_types:
        if not isinstance(kind, str):
            raise Rejected("Use textual grain reference logical types.")
        type_spec(kind)
    for row in ref.rows:
        if not isinstance(row, (tuple, list)) or len(row) != len(grain.columns):
            raise Rejected("Each grain reference row must match the declared grain columns.")
        for value, kind in zip(row, ref.logical_types, strict=True):
            if isinstance(value, str):
                bound(limits, "text_chars", len(value))
            typed_value(value, kind)


def check_reference_schema(grain: Grain, columns: tuple[Column, ...]) -> None:
    if grain.reference is None:
        return
    types = {identifier_key(col.name): col.logical_type for col in columns}
    actual = tuple(types.get(identifier_key(name)) for name in grain.columns)
    if actual != tuple(grain.reference.logical_types):
        raise Rejected("Grain reference logical types must exactly match the output grain columns.")


def assess_grain(grain, baseline, scope):
    requested = tuple(map(identifier_key, grain.columns))
    positions = {identifier_key(col.name): i for i, col in enumerate(baseline.columns)}
    missing = tuple(name for name in grain.columns if identifier_key(name) not in positions)
    groups = tuple(col.name for col in scope.columns[:-1]) if scope.grouped else None
    extra = missing_group = None
    if groups is not None:
        extra = tuple(name for name in groups if identifier_key(name) not in requested)
        actual = set(map(identifier_key, groups))
        missing_group = tuple(name for name in grain.columns if identifier_key(name) not in actual)
    result = GrainResult("missing_columns" if missing else "satisfied", grain.columns,
                         grain.null_policy, missing, extra, missing_group)
    if missing:
        return result
    slots = tuple(positions[name] for name in requested)
    counts = Counter(tuple(row[i] for i in slots) for row in baseline.rows)
    observed = sorted(counts.items(), key=lambda item: canonical(item[0]))
    duplicates = tuple((key, count) for key, count in observed if count > 1)
    nulls = tuple((key, count) for key, count in observed if None in key)
    if duplicates or (nulls and grain.null_policy == "reject"):
        result = replace(result, outcome="violated")
    result = replace(result, duplicates=duplicates, null_combinations=nulls)
    if grain.reference is None:
        return result
    ref = grain.reference
    types = tuple(ref.logical_types)
    rows = tuple(tuple(typed_value(value, kind) for kind, value in zip(types, row, strict=True)) for row in ref.rows)
    provenance = GrainProvenance(ref.source_id, ref.population,
                                 fingerprint((ref.source_id, ref.population, grain.columns, types), rows),
                                 len(rows), types)
    distinct = set(rows)
    absent = tuple(sorted(distinct - counts.keys(), key=canonical))
    unexpected = tuple(sorted(counts.keys() - distinct, key=canonical))
    outcome = result.outcome
    if outcome == "satisfied" and (absent or unexpected):
        outcome = "reference_mismatch"
    return replace(result, outcome=outcome, reference=provenance, reference_rows=tuple(sorted(rows, key=canonical)),
                   absent_from_output=absent, absent_from_reference=unexpected)


def limit_grain(result: GrainResult, budget) -> GrainResult:
    changes = {}
    omissions = []
    for name in ("duplicates", "null_combinations", "absent_from_output", "absent_from_reference", "reference_rows"):
        items = getattr(result, name)
        if items is not None:
            changes[name], omitted = budget.take(items)
            if omitted:
                omissions.append((name, omitted))
    return replace(result, **changes, omissions=tuple(omissions))
