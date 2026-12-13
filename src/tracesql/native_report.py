"""Typed records for the native mode of the shared report."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from .report import Evidence, Report

Value = str | date | Decimal | bool | None
Group = tuple[str | date | None, ...]


@dataclass(frozen=True)
class Column:
    name: str
    logical_type: str


@dataclass(frozen=True)
class TableResult:
    columns: tuple[Column, ...]
    rows: tuple[tuple[Value, ...], ...]


@dataclass(frozen=True)
class InputPopulation:
    relation: str
    columns: tuple[Column, ...]
    rows: int


@dataclass(frozen=True)
class SnapshotProvenance:
    id: str
    population: str
    completeness: Literal["complete", "partial", "unknown"]
    sha256: str
    inputs: tuple[InputPopulation, ...]


@dataclass(frozen=True)
class KeyCount:
    key: str
    rows: int


@dataclass(frozen=True)
class Population:
    rows: int
    distinct_non_null_keys: int
    null_key_rows: int
    repeated_keys: tuple[KeyCount, ...]


@dataclass(frozen=True)
class Checkpoint:
    id: str
    population: Population


@dataclass(frozen=True)
class KeyFlow:
    key: str | None
    input_rows: int
    before_filter_rows: int
    output_rows: int
    eliminated_at: Literal["join", "where"] | None


@dataclass(frozen=True)
class MatchFrequency:
    partners_per_input_row: int
    input_rows: int


@dataclass(frozen=True)
class KeyMatches:
    key: str | None
    partner_matches: int
    unmatched_input_rows: int


@dataclass(frozen=True)
class JoinMatches:
    kind: str
    right_relation: str
    right_rows: int
    right_null_join_keys: int
    distribution: tuple[MatchFrequency, ...]
    by_key: tuple[KeyMatches, ...]


@dataclass(frozen=True)
class PredicateOutcomes:
    true: int
    false: int
    unknown: int


@dataclass(frozen=True)
class DiagnosticQuery:
    id: str
    sql: str


@dataclass(frozen=True)
class Amount:
    state: Literal["absent", "null", "value"]
    value: Decimal | None


@dataclass(frozen=True)
class ContributionChange:
    key: str | None
    group: Group | None
    comparator: Amount
    observed: Amount
    delta: Decimal | None


@dataclass(frozen=True)
class ComparatorProvenance:
    kind: Literal["before_filter", "supplied"]
    label: str
    source_id: str
    sha256: str
    contribution_rows: int


@dataclass(frozen=True)
class Reconciliation:
    comparator: ComparatorProvenance
    by_key: tuple[ContributionChange, ...]
    by_group: tuple[ContributionChange, ...]
    by_key_and_group: tuple[ContributionChange, ...]
    comparator_total: Amount
    observed_total: Amount
    net_change: Decimal | None
    known_group_change: Decimal
    unknown_group_changes: int
    change_outside_known_groups: Decimal | None
    grouped_baseline_reconciled: bool


@dataclass(frozen=True)
class NativeDiagnostics:
    shape: Literal["grouped_sum", "projection_filter"]
    business_key: str
    business_key_relation: str
    snapshot: SnapshotProvenance
    original_sql: str
    baseline: TableResult
    baseline_preserved: bool
    ordering: Literal["query_order", "canonical_row_bag"]
    checkpoints: tuple[Checkpoint, ...]
    key_flow: tuple[KeyFlow, ...]
    attribution: Literal["unique_input_key", "key_buckets_only"]
    join_matches: JoinMatches | None
    where: PredicateOutcomes | None
    reconciliation: Reconciliation | None
    diagnostic_sql: tuple[DiagnosticQuery, ...]
    evidence: Evidence = Evidence.DATA_DEPENDENT


@dataclass(frozen=True)
class NativeReport(Report):
    mode: str = "native"
    schema_version: str = "1.1"
    native: NativeDiagnostics | None = None
