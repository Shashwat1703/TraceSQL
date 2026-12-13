"""Version 1.3 of the shared report for generalized snapshot and CSV diagnostics."""

from collections import Counter
from dataclasses import asdict, dataclass, replace
import json
from typing import TYPE_CHECKING

from .csv_ingest import CsvValidation
from .native_report import Amount, Column, DiagnosticQuery, PredicateOutcomes, SnapshotProvenance, TableResult, Value
from .planner_limits import PlannerLimits
from .planner_queries import CheckpointSpec
from .report import Coverage, Gap, Report, encode_value

if TYPE_CHECKING:
    from .planner_grain import GrainResult

GRAMMAR = (
    "One read-only DuckDB SELECT with explicit named projections and top-level nonrecursive CTEs.",
    "Ordinary INNER and LEFT same-type equijoins, VARCHAR equality to a string literal, "
    "explicit grouping columns and one aliased DECIMAL SUM.",
)
LIMITATIONS = (
    "Trusted-local diagnostic profile. Checkpoints are logical SQL populations.",
    "Evidence applies to the supplied snapshot. Completeness is caller-declared.",
    "Attribution follows one primary-left-path VARCHAR key in buckets. Occurrence-level lineage is unavailable.",
    "Generalized contribution evidence is retained arithmetic. Supplied numerical comparator reconciliation "
    "is available in the existing native adapter.",
    "Checkpoint selection changes report detail only. All active verification dependencies still execute.",
)


@dataclass(frozen=True)
class KeyMultiplicity:
    key: str | None
    before: int | None
    after: int
    delta: int | None
    newly_repeated: bool
    previously_repeated: bool
    eliminated: bool


def multiplicity(key, before, after):
    return KeyMultiplicity(key, before, after, None if before is None else after - before,
                           before is not None and before <= 1 < after,
                           before is not None and before > 1,
                           key is not None and before is not None and before > 0 and after == 0)


@dataclass(frozen=True)
class KeyEvidence:
    column: str
    distinct_non_null: int
    null_rows: int
    repeated_non_null: int
    eliminated_non_null: int
    newly_repeated_non_null: int
    previously_repeated_non_null: int
    added_occurrences: int | None
    removed_occurrences: int | None
    null_bucket: KeyMultiplicity | None
    observations: tuple[KeyMultiplicity, ...]
    omitted: int


class EvidenceBudget:
    """Allocate one report-wide allowance for per-key and grain evidence items."""

    def __init__(self, limit: int):
        self.remaining = limit
        self.omitted = 0

    def take(self, items: tuple) -> tuple[tuple, int]:
        result = items[:self.remaining]
        self.remaining -= len(result)
        omitted = len(items) - len(result)
        self.omitted += omitted
        return result, omitted


def count_keys(check):
    return Counter(row[check.key_index] for row in check.result.rows)


def summarize_keys(check, budget: EvidenceBudget) -> KeyEvidence | None:
    if check.key_index is None:
        return None
    after = count_keys(check)
    previous = check.previous
    before = count_keys(previous) if previous is not None and previous.key_index is not None else None
    incoming = before if before is not None else Counter()
    observations = tuple(multiplicity(key, incoming[key] if before is not None else None, after[key])
                         for key in sorted((after.keys() | incoming.keys()) - {None},
                                           key=lambda key: (incoming[key] == after[key], key)))
    null = None
    if None in after or None in incoming:
        null = multiplicity(None, incoming[None] if before is not None else None, after[None])
    shown, omitted = budget.take(observations)
    all_buckets = (*observations, null) if null is not None else observations
    added = None if before is None else sum(max(item.delta, 0) for item in all_buckets)
    removed = None if before is None else sum(max(-item.delta, 0) for item in all_buckets)
    return KeyEvidence(check.result.columns[check.key_index].name, len(after) - int(None in after), after[None],
                       sum(key is not None and count > 1 for key, count in after.items()),
                       sum(item.eliminated for item in observations), sum(item.newly_repeated for item in observations),
                       sum(item.previously_repeated for item in observations), added, removed, null, shown, omitted)


@dataclass(frozen=True)
class MatchEvidence:
    kind: str
    right_input: str
    distribution: tuple[tuple[int, int], ...]
    left_null_join_rows: int
    right_null_join_rows: int
    by_key: tuple[tuple[str | None, int, int], ...] | None
    omitted: int


@dataclass(frozen=True)
class Contribution:
    group: tuple[Value, ...]
    amount: Amount
    key: str | None = None


def retained_amount(value):
    return Amount("null" if value is None else "value", value)


@dataclass(frozen=True)
class ContributionEvidence:
    scope_id: str
    output_checkpoint_id: str
    group_columns: tuple[Column, ...]
    measure: Column
    by_group: tuple[Contribution, ...]
    by_key_and_group: tuple[Contribution, ...] | None
    omitted_groups: int
    omitted_key_groups: int
    coverage: str = "verified"


@dataclass(frozen=True)
class CheckpointEvidence:
    id: str
    columns: tuple[Column, ...]
    rows: int
    attribution: str
    business_key: KeyEvidence | None
    matches: MatchEvidence | None = None
    predicate: PredicateOutcomes | None = None


@dataclass(frozen=True)
class ScopeInput:
    alias: str
    target_id: str


@dataclass(frozen=True)
class ScopeEvidence:
    id: str
    name: str | None
    inputs: tuple[ScopeInput, ...]
    cte_dependencies: tuple[str, ...]
    output_columns: tuple[Column, ...]
    coverage: str


@dataclass(frozen=True)
class GeneralizedReport(Report):
    mode: str = "generalized"
    schema_version: str = "1.3"
    grammar: tuple[str, ...] = GRAMMAR
    baseline_verification: str = "not_assessed"
    limits: PlannerLimits | None = None
    snapshot: SnapshotProvenance | None = None
    snapshot_sha256: str | None = None
    ingestion: CsvValidation | None = None
    ingestion_outcome: str | None = None
    baseline: TableResult | None = None
    baseline_rows: int | None = None
    source_key: tuple[str, str] | None = None
    source_key_population: KeyEvidence | None = None
    scopes: tuple[ScopeEvidence, ...] = ()
    checkpoint_plan: tuple[CheckpointSpec, ...] = ()
    checkpoints: tuple[CheckpointEvidence, ...] = ()
    diagnostic_sql: tuple[DiagnosticQuery, ...] = ()
    contributions: tuple[ContributionEvidence, ...] = ()
    grain: "GrainResult | None" = None
    hidden_checkpoints: int = 0
    omitted_evidence_items: int = 0
    omitted_sections: tuple[str, ...] = ()

    def to_json(self) -> str:
        return _ENCODER.encode(asdict(self)) + "\n"


_ENCODER = json.JSONEncoder(sort_keys=True, separators=(",", ":"), default=encode_value, ensure_ascii=True)


def fits(report: GeneralizedReport, limit: int) -> bool:
    size = 1  # Newline. The encoder emits ASCII, so chars and UTF-8 bytes agree.
    for part in _ENCODER.iterencode(asdict(report)):
        size += len(part)
        if size > limit:
            return False
    return True


def fit_report(report: GeneralizedReport, limit: int) -> GeneralizedReport:
    if fits(report, limit):
        return report
    reduced = replace(
        report, baseline=None, source_key_population=None, checkpoints=(), diagnostic_sql=(), contributions=(), grain=None,
        omitted_sections=("baseline", "source_key_population", "checkpoints", "diagnostic_sql", "contributions", "grain"),
        coverage=report.coverage | {"presentation": Coverage.PARTIAL},
        gaps=(*report.gaps, Gap("report_size_limit", detail="Evidence exceeded the report byte budget. "
                                                        "Select fewer checkpoints or reduce the workload.")),
    )
    if fits(reduced, limit):
        return reduced
    compact = replace(
        reduced, snapshot=None, ingestion=None, source_relations=(), source_key=None, scopes=(), checkpoint_plan=(),
        gaps=(*report.gaps[:1], reduced.gaps[-1]),
        omitted_sections=(*reduced.omitted_sections, "snapshot", "ingestion", "source_relations", "source_key",
                          "scopes", "checkpoint_plan"),
    )
    if fits(compact, limit):
        return compact
    # Failure text and scope IDs can be derived from the caller's input. Keep
    # the status and primary code while omitting the rest of the gap payload.
    codes = (Gap(report.gaps[0].code),) if report.gaps else ()
    minimal = GeneralizedReport(
        status=report.status, coverage=compact.coverage, dialect=report.dialect, parser=report.parser,
        provenance=report.provenance, limitations=(), grammar=(), execution_engine=report.execution_engine,
        baseline_verification=report.baseline_verification, baseline_rows=report.baseline_rows,
        snapshot_sha256=report.snapshot_sha256,
        gaps=(*codes, Gap("report_size_limit")), omitted_sections=(*compact.omitted_sections, "gap_details"),
    )
    if not fits(minimal, limit):
        raise AssertionError("The minimal generalized envelope exceeds the configured budget.")
    return minimal
