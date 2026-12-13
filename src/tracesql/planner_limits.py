"""Trusted-local resource budgets for generalized diagnostics."""

from dataclasses import dataclass, fields

from .native_snapshot import Rejected


class BudgetExceeded(Rejected):
    def __init__(self, name: str, limit: int):
        super().__init__(f"The diagnostic job exceeds {name} ({limit}). Reduce the input or checkpoint workload.")
        self.name = name


@dataclass(frozen=True)
class PlannerLimits:
    sql_chars: int = 16_384
    tokens: int = 4_096
    syntax_depth: int = 48
    source_relations: int = 8
    source_rows: int = 1_000
    columns: int = 32
    text_chars: int = 1_024
    ctes: int = 8
    joins_per_scope: int = 3
    sibling_queries: int = 48
    sibling_sql_bytes: int = 131_072
    checkpoint_rows: int = 2_000
    retained_rows: int = 12_000
    statement_ms: int = 2_000
    key_evidence: int = 256
    report_bytes: int = 262_144


# Engineering ceilings bound configuration mistakes. Raising defaults still needs
# independent workload evidence. In particular, these ceilings are not capacity claims.
CEILINGS = PlannerLimits(sql_chars=65_536, tokens=12_288, syntax_depth=64, source_relations=16,
                         source_rows=5_000, columns=64, text_chars=4_096, ctes=16, joins_per_scope=8,
                         sibling_queries=96, sibling_sql_bytes=524_288, checkpoint_rows=10_000,
                         retained_rows=40_000, statement_ms=10_000, key_evidence=2_000, report_bytes=1_048_576)


def validate_limits(limits: PlannerLimits) -> None:
    for field in fields(limits):
        name = field.name
        low = 4096 if name == "report_bytes" else 1
        value = getattr(limits, name)
        high = getattr(CEILINGS, name)
        if type(value) is not int or not low <= value <= high:
            raise Rejected(f"Set {name} to an integer between {low} and {high}.")


def bound(limits: PlannerLimits, name: str, actual: int) -> None:
    limit = getattr(limits, name)
    if actual > limit:
        raise BudgetExceeded(name, limit)
