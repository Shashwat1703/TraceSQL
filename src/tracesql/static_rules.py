"""Projection and join diagnostics for the parser-only profile."""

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
    node: exp.Expr | None = None


def select_stars(scope: Scope) -> Iterator[RuleMatch]:
    if isinstance(scope.expression, exp.Select):
        for item in scope.expression.selects:
            star = item.find(exp.Star) if item.is_star else None
            if star is not None and star.meta.get("source_star"):
                yield RuleMatch(
                    STAR, rendered(item, "SELECT"), Evidence.STRUCTURAL_FACT, (),
                    "The output projection depends on the available input columns.",
                    "Compare the output column list in the target catalog with the intended projection.", node=item,
                )


def conjuncts(expression: exp.Expr) -> Iterator[exp.Expr]:
    expression = expression.unnest()
    if isinstance(expression, exp.And):
        yield from conjuncts(expression.left)
        yield from conjuncts(expression.right)
    else:
        yield expression


def nullable_truths(predicate, alias):
    """Possible WHERE truth values on an unmatched row. None means outside the profile."""
    predicate = predicate.unnest()
    if not any(col.table == alias for col in predicate.find_all(exp.Column)):
        return {True, False, None}
    if isinstance(predicate, exp.Or):
        a, b = nullable_truths(predicate.left, alias), nullable_truths(predicate.right, alias)
        if a is None or b is None:
            return None
        return {True if True in (x, y) else None if None in (x, y) else False for x in a for y in b}
    if isinstance(predicate, exp.Not):
        values = nullable_truths(predicate.this, alias)
        return None if values is None else {None if x is None else not x for x in values}
    if (isinstance(predicate, (exp.Is, exp.NullSafeEQ)) and isinstance(predicate.expression, exp.Null)
            and isinstance(predicate.this, exp.Column) and predicate.this.table == alias):
        return {True}
    if isinstance(predicate, COMPARISONS):
        operands = (predicate.left.unnest(), predicate.right.unnest())
        if all(isinstance(x, (exp.Column, exp.Literal, exp.Boolean)) for x in operands):
            return {None}
    return None


def supported_equijoin(on, right, prior):
    if on is None:
        return False
    for term in conjuncts(on):
        if not (isinstance(term, exp.EQ) and isinstance(term.left, exp.Column)
                and isinstance(term.right, exp.Column)):
            return False
        a, b = term.left.table, term.right.table
        if not ((a == right and b in prior) or (b == right and a in prior)):
            return False
    return True


def risks(scope: Scope, aliases: set[str], states, observations) -> Iterator[RuleMatch]:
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
    joins = query.args.get("joins") or ()
    for join in joins:
        right = join.this.alias_or_name
        on = join.args.get("on")
        nullable = set()
        if join.side in {"LEFT", "FULL"} and right in aliases:
            nullable.add(right)
        if join.side in {"RIGHT", "FULL"}:
            if len(joins) == 1:
                nullable.update(prior & aliases)
            elif where:
                states[NULL_REJECTION] = "partial"
        if nullable and where:
            for predicate in conjuncts(where.this):
                outcomes = [nullable_truths(predicate, alias) for alias in nullable]
                if None in outcomes:
                    states[NULL_REJECTION] = "partial"
                if any(truths is not None and True not in truths for truths in outcomes):
                    yield RuleMatch(
                        NULL_REJECTION, rendered(predicate, "WHERE"), Evidence.CONDITIONAL_RISK,
                        ("The outer join produces unmatched rows on the side tested by WHERE.",),
                        "The predicate can exclude NULL-extended rows from the outer join.",
                        "Compare preserved-side business keys immediately before and after WHERE. "
                        "Check whether previously unmatched keys disappear.",
                        (rendered(join, "JOIN"),), node=predicate,
                    )

        equijoin = right in aliases and supported_equijoin(on, right, prior & aliases)
        supported_side = join.side in {"", "LEFT"} and join.kind in {"", "INNER", "OUTER"}
        if equijoin:
            observations.append({"kind": "join_cardinality", "alias": right,
                                 "matches_per_row": "unverified"})
        if sums and not (equijoin and supported_side):
            states[FANOUT] = "partial"
        if equijoin and supported_side:
            measures = [measure for measure in sums if measure.this.table in prior & aliases]
            if measures:
                yield RuleMatch(
                    FANOUT, rendered(join, "JOIN"), Evidence.CONDITIONAL_RISK,
                    ("The right-side join key can match more than once for a left input row.",
                     "The repeated rows reach SUM and were intended to contribute once."),
                    "Multiple matches can repeat values entering SUM.",
                    "Count matches per left input key before aggregation. Compare per-key SUM inputs "
                    "with the intended grain, including keys with zero matches.",
                    tuple(rendered(measure, "SELECT") for measure in measures), node=join,
                )
        prior.add(right)


def ancestors_in_select(node: exp.Expr, query: exp.Select) -> Iterator[exp.Expr]:
    while node is not None and node is not query:
        yield node
        node = node.parent
