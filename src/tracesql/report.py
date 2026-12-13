"""Versioned, JSON-serializable contracts shared by TraceSQL adapters."""

import json
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

SCHEMA_VERSION = "1.0"


class Status(StrEnum):
    COMPLETED = "completed"
    INCOMPLETE = "incomplete"
    UNSUPPORTED = "unsupported"
    REJECTED = "rejected"
    FAILED = "failed"


class Coverage(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    NOT_ASSESSED = "not_assessed"
    NOT_APPLICABLE = "not_applicable"


class Evidence(StrEnum):
    STRUCTURAL_FACT = "structural_fact"
    CONDITIONAL_RISK = "conditional_risk"
    SCHEMA_DEPENDENT = "schema_dependent"
    DATA_DEPENDENT = "data_dependent"
    BUSINESS_DEPENDENT = "business_dependent"


@dataclass(frozen=True)
class Fragment:
    sql: str
    precision: str
    clause: str | None = None


@dataclass(frozen=True)
class SourceFragment(Fragment):
    """Half-open Unicode code-point offsets in the normalized input."""

    start: int = 0
    end: int = 0


@dataclass(frozen=True)
class Template:
    kind: str
    fragment: SourceFragment
    transformation: str


@dataclass(frozen=True)
class Gap:
    code: str
    fragment: Fragment | None = None
    detail: str | None = None
    id: str | None = None


@dataclass(frozen=True)
class Finding:
    id: str
    rule_id: str
    statement_id: str
    scope_id: str
    fragment: Fragment
    severity: str
    confidence: str
    evidence: Evidence
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    consequence: str
    verification: str
    related_fragments: tuple[Fragment, ...] = ()


@dataclass(frozen=True)
class StaticFinding(Finding):
    navigation: SourceFragment | None = None


@dataclass(frozen=True)
class SourceRelation:
    id: str
    name: str
    kind: str = "catalog_unverified"


@dataclass(frozen=True)
class Dependency:
    source_id: str
    target_id: str
    kind: str
    alias: str | None = None


@dataclass(frozen=True)
class ColumnReference:
    fragment: Fragment
    source_scope_id: str
    target_id: str
    resolution: str


@dataclass(frozen=True)
class Scope:
    id: str
    parent_id: str | None
    kind: str
    gaps: tuple[Gap, ...] = ()
    dependency_gap_scope_ids: tuple[str, ...] = ()
    column_references: tuple[ColumnReference, ...] = ()


@dataclass(frozen=True)
class StaticScope(Scope):
    fragment: Fragment | None = None
    joins: tuple[Fragment, ...] = ()
    grouping: Fragment | None = None
    rule_states: dict[str, str] | None = None
    observations: tuple[dict, ...] = ()
    navigation: SourceFragment | None = None


@dataclass(frozen=True)
class Statement:
    id: str
    status: Status
    coverage: dict[str, Coverage]
    fragment: Fragment | None = None
    gaps: tuple[Gap, ...] = ()
    scopes: tuple[Scope, ...] = ()
    dependencies: tuple[Dependency, ...] = ()


@dataclass(frozen=True)
class StaticStatement(Statement):
    templates: tuple[Template, ...] = ()
    expected_grain: tuple[str, ...] = ()


@dataclass(frozen=True)
class Engine:
    name: str
    version: str


@dataclass(frozen=True)
class Provenance:
    analyzer_version: str
    profile: str
    input_sha256: str | None
    normalization: str


@dataclass(frozen=True)
class Report:
    status: Status
    coverage: dict[str, Coverage]
    dialect: str
    parser: Engine
    provenance: Provenance
    limitations: tuple[str, ...]
    statements: tuple[Statement, ...] = ()
    findings: tuple[Finding, ...] = ()
    source_relations: tuple[SourceRelation, ...] = ()
    gaps: tuple[Gap, ...] = ()
    execution_engine: Engine | None = None
    mode: str = "static"
    schema_version: str = SCHEMA_VERSION

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True, default=encode_value) + "\n"


def encode_value(value):
    """Serialize exact DECIMAL values and ISO DATEs without conversion to floats."""
    if type(value) is Decimal and value.is_finite():
        return format(value, "f")
    if type(value) is date:
        return value.isoformat()
    raise TypeError(f"Unsupported report value: {type(value).__name__}")
