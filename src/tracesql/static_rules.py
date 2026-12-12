"""Initial clause-level detectors. Findings describe potential effects."""

from collections.abc import Iterator
from dataclasses import dataclass

from sqlglot import exp
from sqlglot.optimizer.scope import Scope

from .report import Evidence, Fragment
from .static_sql import rendered

STAR = "select_star"
NULL_REJECTION = "outer_join_null_rejection"
FANOUT = "join_fanout"
COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)


@dataclass(frozen=True)
class RuleMatch:
    rule: str
    fragment: Fragment
    evidence: Evidence
    assumptions: tuple[str, ...]
    consequence: str
    verification: str
    related: tuple[Fragment, ...] = ()


def select_stars(scope: Scope) -> Iterator[RuleMatch]:
    if isinstance(scope.expression, exp.Select):
        for item in scope.expression.selects:
            if item.is_star:
                yield RuleMatch(
                    STAR, rendered(item, "SELECT"), Evidence.STRUCTURAL_FACT, (),
                    "The output projection depends on the available input columns.",
                    "Compare the output column list in the target catalog with the intended projection.",
                )


def conjuncts(expression: exp.Expr) -> Iterator[exp.Expr]:
    expression = expression.unnest()
    if isinstance(expression, exp.And):
        yield from conjuncts(expression.left)
        yield from conjuncts(expression.right)
    else:
        yield expression


def risks(scope: Scope, aliases: set[str]) -> Iterator[RuleMatch]:
    query = scope.expression
    if not isinstance(query, exp.Select):
        return

    source = query.args.get("from_")
    prior = {source.this.alias_or_name} if source and source.this is not None else set()
    projection_nodes = {id(node) for node in query.selects}
    sums = [
        node for node in scope.find_all(exp.Sum)
        if isinstance(node.this, exp.Column)
        and node.find_ancestor(exp.Window) is None
        and any(id(ancestor) in projection_nodes for ancestor in ancestors_in_select(node, query))
    ]
    where = query.args.get("where")
    for join in query.args.get("joins") or ():
        right = join.this.alias_or_name
        on = join.args.get("on")
        if join.side == "LEFT" and where and right in aliases:
            for predicate in conjuncts(where.this):
                if not isinstance(predicate, COMPARISONS):
                    continue
                operands = ((predicate.left, predicate.right), (predicate.right, predicate.left))
                if any(
                    isinstance(column, exp.Column) and column.table == right and isinstance(literal, exp.Literal)
                    for column, literal in operands
                ):
                    yield RuleMatch(
                        NULL_REJECTION, rendered(predicate, "WHERE"), Evidence.CONDITIONAL_RISK,
                        ("The LEFT JOIN has unmatched rows and the right-side column resolves as written.",),
                        "The predicate can exclude NULL-extended rows from the LEFT JOIN.",
                        "Compare distinct left business keys immediately before and after WHERE. "
                        "Check whether previously unmatched keys disappear.",
                        (rendered(join, "JOIN"),),
                    )

        if (
            join.side in {"", "LEFT"} and join.kind in {"", "INNER", "OUTER"}
            and isinstance(on, exp.EQ) and isinstance(on.left, exp.Column) and isinstance(on.right, exp.Column)
            and right in aliases
            and {on.left.table, on.right.table} <= aliases
            and ((on.left.table == right and on.right.table in prior)
                 or (on.right.table == right and on.left.table in prior))
        ):
            measures = [measure for measure in sums if measure.this.table in prior & aliases]
            if measures:
                yield RuleMatch(
                    FANOUT, rendered(join, "JOIN"), Evidence.CONDITIONAL_RISK,
                    ("The right-side join key can match more than once for a left input row.",
                     "The repeated rows reach SUM and were intended to contribute once."),
                    "Multiple matches can repeat values entering SUM.",
                    "Count matches per left input key before aggregation. Compare per-key SUM inputs "
                    "with the intended grain, including keys with zero matches.",
                    tuple(rendered(measure, "SELECT") for measure in measures),
                )
        prior.add(right)


def ancestors_in_select(node: exp.Expr, query: exp.Select) -> Iterator[exp.Expr]:
    while node is not None and node is not query:
        yield node
        node = node.parent
