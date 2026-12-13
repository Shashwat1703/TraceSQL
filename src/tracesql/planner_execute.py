"""Run native statements on a private, bounded in-memory snapshot."""

from dataclasses import dataclass

import duckdb

from .native_metrics import Mismatch
from .native_report import Column, TableResult
from .native_snapshot import identifier, materialize
from .native_sql import require
from .planner_limits import bound
from .planner_verify import equal_result

ENGINE_CONFIG = {
    "threads": "1",
    "enable_external_access": "false",
    "autoinstall_known_extensions": "false",
    "autoload_known_extensions": "false",
    "memory_limit": "64MiB",
    "temp_directory": "",
}


class BaselineMismatch(Mismatch):
    """A baseline schema or repeated baseline result disagreed."""


@dataclass(frozen=True)
class Execution:
    baseline: TableResult
    materialized: dict[str, TableResult]
    siblings: dict[tuple[str, str], TableResult]


def execute(plan, queries, relations, limits) -> Execution:
    retained = 0

    def read(connection, sql):
        nonlocal retained
        cursor = connection.execute(sql)
        columns = tuple(Column(name, str(kind)) for name, kind, *_ in cursor.description)
        available = min(limits.checkpoint_rows, limits.retained_rows - retained)
        rows = tuple(cursor.fetchmany(available + 1))
        bound(limits, "checkpoint_rows", len(rows))
        retained += len(rows)
        bound(limits, "retained_rows", retained)
        return TableResult(columns, rows)

    with duckdb.connect(":memory:", config=ENGINE_CONFIG) as connection:
        connection.execute("SET max_temp_directory_size = '0 bytes'")
        connection.execute(f"SET max_execution_time = {limits.statement_ms}")
        connection.execute("SET lock_configuration = true")
        materialize(connection, relations)
        connection.execute("BEGIN TRANSACTION READ ONLY")
        materialized = {}
        for relation in relations:
            result = read(connection, f"SELECT * FROM {identifier(relation.name)}")
            equal_result(result, relation.columns, relation.rows, "registered input")
            materialized[relation.name] = result
        original = plan.original_sql
        statements = connection.extract_statements(original)
        require(len(statements) == 1 and statements[0].type == duckdb.StatementType.SELECT,
                "DuckDB did not recognize a single read-only SELECT.")
        baseline = read(connection, original)
        if baseline.columns != plan.scopes[-1].columns:
            raise BaselineMismatch("The baseline schema differs from the declared binding.")
        siblings = {query.id: read(connection, query.sql) for query in queries}
        after = read(connection, original)
        try:
            equal_result(after, baseline.columns, baseline.rows, "baseline stability")
        except Mismatch as error:
            raise BaselineMismatch("The repeated baseline differed in schema or row multiplicity.") from error
    return Execution(baseline, materialized, siblings)
