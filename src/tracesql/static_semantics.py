"""Scope-local diagnostics for the bounded static workbench profile."""

from collections import Counter
from decimal import Decimal, InvalidOperation

from sqlglot import exp

from .report import Evidence
from . import static_limits as limits
from .static_rules import FANOUT, NULL_REJECTION, STAR, RuleMatch, conjuncts, risks, select_stars
from .static_sql import rendered

NULL_COMPARE = "null_comparison"
NOT_IN = "not_in_null"
DIVISION = "division_zero"
GRAIN = "declared_grain"
WINDOW = "window_order_ties"
SET = "set_operation"
TEMPORAL = "temporal_join"
RULES = (STAR, NULL_REJECTION, FANOUT, NULL_COMPARE, NOT_IN, DIVISION, GRAIN, WINDOW, SET, TEMPORAL)


def nonnull_filter(condition, column):
    return condition and any(
        isinstance(term, exp.Not) and isinstance(term.this, exp.Is)
        and term.this.this == column and isinstance(term.this.expression, exp.Null)
        for term in conjuncts(condition.this)
    )


def not_in(node, states):
    operand = node.this.unnest()
    if not isinstance(operand, exp.In):
        return
    states.setdefault(NOT_IN, "no_finding")
    if isinstance(operand.this, exp.Tuple):
        states[NOT_IN] = "unsupported"
        return
    if any(isinstance(x.unnest(), exp.Null) for x in operand.expressions):
        yield RuleMatch(NOT_IN, rendered(node, "NOT IN"), Evidence.STRUCTURAL_FACT, (),
                        "A NULL list member prevents this scalar NOT IN from returning TRUE.",
                        "Check whether NULL belongs in the exclusion list.", node=node)
    elif operand.args.get("query"):
        query = operand.args["query"].this
        if not isinstance(query, exp.Select) or len(query.selects) != 1:
            states[NOT_IN] = "partial"
            return
        value = query.selects[0].unalias().unnest()
        if isinstance(value, (exp.Literal, exp.Boolean, exp.Count)):
            return
        if not isinstance(value, exp.Column) or value.is_star:
            states[NOT_IN] = "partial"
            return
        if query.args.get("group"):
            states[NOT_IN] = "partial"
            return
        if not nonnull_filter(query.args.get("where"), value):
            yield RuleMatch(NOT_IN, rendered(node, "NOT IN"), Evidence.SCHEMA_DEPENDENT,
                            ("The subquery returns at least one NULL in its projected key.",),
                            "A NULL from the exclusion query can make nonmatching comparisons UNKNOWN.",
                            "Check key nullability and count NULLs in the subquery result.", node=node)
    elif any(not isinstance(x.unnest(), (exp.Literal, exp.Boolean)) for x in operand.expressions):
        states[NOT_IN] = "partial"


def numeric_sign(node):
    value = node.unnest()
    if isinstance(value, exp.Neg):
        return numeric_sign(value.this)
    if isinstance(value, exp.Literal) and not value.is_string:
        try:
            return "zero" if Decimal(value.this).is_zero() else "nonzero"
        except InvalidOperation:
            pass
    return None


def denominator(node):
    node = node.unnest()
    sign = numeric_sign(node)
    if sign:
        return sign
    if isinstance(node, exp.Null):
        return "safe"
    if isinstance(node, exp.Column):
        return "variable"
    if isinstance(node, exp.Nullif) and numeric_sign(node.expression) == "zero":
        return "safe"
    if isinstance(node, exp.Case) and node.this is None:
        arms = node.args["ifs"]
        default = node.args.get("default")
        if len(arms) == 1 and default is not None:
            condition = arms[0].this
            true = arms[0].args["true"]
            if (zero_test(condition, default) == "zero" and denominator(true) in ("safe", "nonzero")
                    or zero_test(condition, true) == "nonzero" and denominator(default) in ("safe", "nonzero")):
                return "safe"
        return "unknown"
    if isinstance(node, exp.Coalesce):
        outcomes = []
        for branch in [node.this, *node.expressions]:
            state = denominator(branch)
            outcomes.append(state)
            if state in ("nonzero", "zero"):
                break
        if all(x in ("safe", "nonzero") for x in outcomes):
            return "safe"
        if "unknown" not in outcomes:
            return "variable"
    return "unknown"


def zero_test(condition, divisor):
    condition = condition.unnest()
    if isinstance(condition, (exp.EQ, exp.NEQ)):
        for a, b in [(condition.left, condition.right), (condition.right, condition.left)]:
            if a.unnest() == divisor and numeric_sign(b) == "zero":
                return "zero" if isinstance(condition, exp.EQ) else "nonzero"
    return None


def division(node, query, states):
    states.setdefault(DIVISION, "no_finding")
    divisor = node.right.unnest()
    state = denominator(divisor)
    if node.args.get("safe") or state in ("safe", "nonzero"):
        return
    if state == "unknown":
        states[DIVISION] = "partial"
        return
    # A numerator or denominator can be evaluated only within its CASE arm.
    child = node
    while child.parent is not None and child.parent is not query:
        parent = child.parent
        if isinstance(parent, exp.If) and child is parent.args.get("true"):
            if (isinstance(parent.parent, exp.Case) and parent.parent.this is None
                    and zero_test(parent.this, divisor) == "nonzero"):
                return
            states[DIVISION] = "partial"
            return
        if isinstance(parent, exp.Case) and child is parent.args.get("default"):
            if parent.this is None and any(zero_test(arm.this, divisor) == "zero" for arm in parent.args["ifs"]):
                return
            states[DIVISION] = "partial"
            return
        child = parent
    where = query.args.get("where")
    if where and child.arg_key == "expressions" and isinstance(divisor, exp.Column):
        if any(zero_test(term, divisor) == "nonzero" for term in conjuncts(where.this)):
            return
        if any(c == divisor for c in where.find_all(exp.Column)):
            states[DIVISION] = "partial"
            return
    yield RuleMatch(DIVISION, rendered(node, "division"),
                    Evidence.STRUCTURAL_FACT if state == "zero" else Evidence.DATA_DEPENDENT,
                    ("The expression is evaluated with numeric operands.",),
                    ("The divisor is explicitly zero." if state == "zero" else
                     "The divisor can be zero for some input values.")
                    + " The runtime and ANSI configuration determine the outcome.",
                    "Check for zero divisors and confirm the desired NULL or error policy.", node=node)


def grain(query, declared, blocked, states, observations):
    states[GRAIN] = "blocked" if blocked else "no_finding"
    if blocked:
        return
    group = query.args.get("group")
    if group is None and not any(isinstance(x.unalias(), exp.AggFunc) for x in query.selects):
        states[GRAIN] = "unsupported"
        return
    if group and any(value for key, value in group.args.items() if key != "expressions"):
        states[GRAIN] = "unsupported"
        return
    names = [p.output_name for p in query.selects]
    if any(p.is_star for p in query.selects) or any(n > 1 for n in Counter(names).values()):
        states[GRAIN] = "blocked"
        return
    dimensions = set()
    for col in group.expressions if group else ():
        if not isinstance(col, exp.Column):
            states[GRAIN] = "unsupported"
            return
        outputs = [p.output_name for p in query.selects if p.unalias() == col]
        if len(outputs) != 1:
            states[GRAIN] = "blocked"
            return
        dimensions.add(outputs[0])
    missing, extra = sorted(declared - dimensions), sorted(dimensions - declared)
    observations.append({"kind": GRAIN, "grouped_output_names": sorted(dimensions),
                         "missing": missing, "additional": extra})
    if missing or extra:
        yield RuleMatch(GRAIN, rendered(group or query.selects[0], "GROUP BY"),
                        Evidence.BUSINESS_DEPENDENT,
                        ("The declaration names the intended output dimensions.",),
                        f"Declared dimensions absent from grouping: {missing}. "
                        f"Additional grouping dimensions: {extra}.",
                        "Confirm the intended dimensions and check counts per declared key on data.", node=group)


def date_operand(node):
    if type(node) is exp.Cast and node.to.is_type("date", "timestamp", "timestamptz", "timestampntz") and isinstance(node.this, exp.Column):
        return node.this, node.to
    return None


def temporal_overlap(scope):
    """Recognize an explicit key and a half-open, consistently date-typed interval."""
    query = scope.expression
    source = query.args.get("from_")
    joins = query.args.get("joins") or ()
    if not source or len(joins) != 1:
        return
    join = joins[0]
    left, right = source.this.alias_or_name, join.this.alias_or_name
    if join.side not in ("", "LEFT") or join.kind not in ("", "INNER", "OUTER") or not join.args.get("on"):
        return
    keys = False
    bounds = {}
    for term in conjuncts(join.args["on"]):
        if isinstance(term, exp.EQ) and all(isinstance(x, exp.Column) for x in (term.left, term.right)):
            if {term.left.table, term.right.table} != {left, right}:
                return
            keys = True
            continue
        if type(term) not in (exp.GTE, exp.LT) or type(term) in bounds:
            return
        point, endpoint = date_operand(term.left), date_operand(term.right)
        if not point or not endpoint or point[0].table != left or endpoint[0].table != right or point[1] != endpoint[1]:
            return
        bounds[type(term)] = (term.left, term.right)
    if keys and exp.GTE in bounds and exp.LT in bounds:
        low_point, low = bounds[exp.GTE]
        high_point, high = bounds[exp.LT]
        if low_point == high_point and low != high:
            yield RuleMatch(TEMPORAL, rendered(join, "JOIN"), Evidence.DATA_DEPENDENT,
                            ("Two right-side intervals overlap for the same equality key.",
                             "A left-side timestamp falls within the overlap."),
                            "The half-open validity interval can match multiple mapping rows.",
                            "For each mapping key, compare interval endpoints for overlap and count matches per input row.",
                            node=join)


class BoundedMatches(list):
    def __init__(self, remaining):
        super().__init__()
        self.remaining = remaining

    def append(self, match):
        limits.check(len(self) + 1, self.remaining, "finding_limit")
        super().append(match)

    def extend(self, matches):
        for match in matches:
            self.append(match)


def combine(previous, current):
    if previous == "not_applicable" or previous == current:
        return current
    if current == "not_applicable":
        return previous
    success = {"no_finding", "observed", "finding"}
    if previous in success and current in success:
        return "finding" if "finding" in (previous, current) else "observed"
    return "partial"


def evaluate(scope, aliases, blocked, declared, remaining):
    query = scope.expression
    states, observations = {}, []
    matches = BoundedMatches(remaining)
    matches.extend(select_stars(scope))
    if isinstance(query, exp.SetOperation):
        if isinstance(query, (exp.Union, exp.Except)) and not query.args.get("by_name"):
            widths = [None if any(p.is_star for p in arm.selects) else len(arm.selects)
                      for arm in (query.left, query.right)]
            width_status = ("unknown" if None in widths else
                            "equal" if widths[0] == widths[1] else "mismatch")
            states[SET] = "observed" if width_status == "equal" else "partial"
            observations.append({"kind": SET, "operator": query.key,
                                 "quantifier": "distinct" if query.args.get("distinct") else "all",
                                 "branch_projection_widths": widths, "projection_width_status": width_status})
        else:
            states[SET] = "unsupported"
    if declared and scope.parent is None:
        if isinstance(query, exp.Select):
            matches.extend(grain(query, declared, blocked, states, observations))
        else:
            states[GRAIN] = "unsupported"
    if isinstance(query, exp.Select):
        states[STAR] = "no_finding"
        joins = query.args.get("joins") or ()
        if joins:
            states[TEMPORAL] = "unsupported"
            states[FANOUT] = "blocked" if blocked else "no_finding"
            if any(j.side in ("LEFT", "RIGHT", "FULL") for j in joins) and query.args.get("where"):
                states[NULL_REJECTION] = "blocked" if blocked else "no_finding"
            if not blocked:
                matches.extend(risks(scope, aliases, states, observations))
                for match in temporal_overlap(scope):
                    states[TEMPORAL] = "finding"
                    matches.append(match)
        for node in scope.walk():
            occurrence = {}
            if isinstance(node, (exp.EQ, exp.NEQ)):
                occurrence.setdefault(NULL_COMPARE, "no_finding")
                if any(isinstance(x.unnest(), exp.Null) for x in (node.left, node.right)):
                    matches.append(RuleMatch(NULL_COMPARE, rendered(node, "comparison"),
                                             Evidence.STRUCTURAL_FACT, (),
                                             "Ordinary comparison with literal NULL yields UNKNOWN.",
                                             "Use IS NULL or IS NOT NULL if testing for missing values.", node=node))
            elif isinstance(node, exp.Not):
                matches.extend(not_in(node, occurrence))
            elif isinstance(node, exp.Div):
                if blocked and node.find(exp.Column):
                    occurrence[DIVISION] = "blocked"
                else:
                    matches.extend(division(node, query, occurrence))
            elif isinstance(node, exp.Window) and isinstance(node.this, (exp.RowNumber, exp.Rank, exp.DenseRank)):
                occurrence.setdefault(WINDOW, "no_finding")
                if isinstance(node.this, exp.RowNumber) and query.args.get("from_"):
                    if not node.args.get("order") or blocked:
                        occurrence[WINDOW] = "blocked" if blocked else "unsupported"
                    else:
                        matches.append(RuleMatch(WINDOW, rendered(node, "OVER"), Evidence.DATA_DEPENDENT,
                            ("Two rows within a partition share all ordering keys.",),
                            "Tied rows can exchange row numbers across evaluations.",
                            "Count repeated ordering tuples within each partition. Add a stable tie-breaker if needed.", node=node))
            for rule, state in occurrence.items():
                states[rule] = combine(states.get(rule, "not_applicable"), state)
    for match in matches:
        states[match.rule] = combine(states.get(match.rule, "not_applicable"), "finding")
    return matches, dict.fromkeys(RULES, "not_applicable") | states, tuple(observations)
