"""Plan stable logical checkpoint dependencies and emit bounded DuckDB siblings."""

from dataclasses import dataclass

from .native_report import Column
from .native_snapshot import identifier
from .planner_limits import PlannerLimits, bound
from .planner_sql import OUTPUT, Plan


def scope_id(scope: str) -> str:
    return f"cte:{scope}" if scope else "query"


def checkpoint_id(scope: str, stage: str) -> str:
    return f"{scope_id(scope)}/{stage}"


@dataclass(frozen=True)
class CheckpointSpec:
    id: str
    scope_id: str
    stage: str
    requires: tuple[str, ...]


def plan_checkpoints(plan: Plan) -> tuple[CheckpointSpec, ...]:
    steps = []
    for scope in plan.scopes:
        if scope.id not in plan.active:
            continue

        def add(stage, *requires):
            step = CheckpointSpec(checkpoint_id(scope.id, stage), scope_id(scope.id), stage, requires)
            steps.append(step)
            return step.id

        def input_dependency(source):
            return (checkpoint_id(source.name, "output"),) if source.cte else ()

        last = add("source", *input_dependency(scope.first))
        for i, join in enumerate(scope.joins, start=1):
            right = add(f"right:{i}", *input_dependency(join.right))
            last = add(f"join:{i}", last, right)
        if scope.predicate:
            last = add("where", last)
        if scope.grouped:
            last = add("pre_aggregation", last)
        add("output", last)
    return tuple(steps)


@dataclass(frozen=True)
class Query:
    scope: str
    stage: str
    sql: str
    columns: tuple[Column, ...]
    ctes: tuple[str, ...] = ()

    @property
    def id(self):
        return self.scope, self.stage


def prefix_columns(inputs):
    return tuple(Column(f"{source.alias}.{col.name}", col.logical_type) for source in inputs for col in source.columns)


def prefix_projection(inputs):
    return ", ".join(
        f"{identifier(source.alias)}.{identifier(col.name)} AS {identifier(f'{source.alias}.{col.name}')}"
        for source in inputs for col in source.columns
    )


def generate(plan: Plan, limits: PlannerLimits) -> tuple[Query, ...]:
    queries = []
    sql_bytes = 0
    definition = dict(plan.cte_definitions)
    scopes = {item.id: item for item in plan.scopes}

    def dependencies(inputs):
        return {name for source in inputs if source.cte for name in (*scopes[source.name].ancestors, source.name)}

    for scope in plan.scopes:
        if scope.id not in plan.active:
            continue
        scope_id = scope.id
        def add(stage, text, columns, needed):
            nonlocal sql_bytes
            ctes = tuple(name for name in definition if name in needed)
            prefix = "WITH " + ", ".join(definition[name] for name in ctes) + " " if ctes else ""
            sql = prefix + text
            sql_bytes += len(sql.encode("utf-8"))
            bound(limits, "sibling_sql_bytes", sql_bytes)
            bound(limits, "sibling_queries", len(queries) + 1)
            queries.append(Query(scope_id, stage, sql, columns, ctes))

        inputs = scope.inputs
        clauses = f"FROM {scope.first.sql}"
        initial = inputs[:1]
        add("source", f"SELECT {prefix_projection(initial)} {clauses}", prefix_columns(initial), dependencies(initial))
        for i, join in enumerate(scope.joins, start=1):
            right = (join.right,)
            add(f"right:{i}", f"SELECT {prefix_projection(right)} FROM {join.right.sql}",
                prefix_columns(right), dependencies(right))
            clauses += f" {join.sql}"
            included = inputs[:i + 1]
            add(f"join:{i}", f"SELECT {prefix_projection(included)} {clauses}",
                prefix_columns(included), dependencies(included))
        if scope.predicate:
            add("where", f"SELECT {prefix_projection(inputs)} {clauses} {scope.predicate.sql}",
                prefix_columns(inputs), dependencies(inputs))
        if scope_id != OUTPUT:
            add("output", f"SELECT * FROM {identifier(scope_id)}", scope.columns, (*scope.ancestors, scope_id))
    return tuple(queries)
