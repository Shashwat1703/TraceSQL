"""Local, caller-owned DuckDB snapshots and baseline-preserving diagnostics."""

from collections import Counter
from dataclasses import replace
from hashlib import sha256
from importlib.metadata import version

import duckdb

from .native_metrics import Comparator, Mismatch, check_key_flow, count_matches, reconcile, validate_comparator
from .native_report import (
    Column, DiagnosticQuery, NativeDiagnostics, NativeReport, PredicateOutcomes, TableResult,
)
from .native_snapshot import Rejected, Snapshot, canonical, identifier, materialize, validate_snapshot
from .native_sql import Unparsed, Unsupported, plan_sql
from .syntax import Malformed, native_gap
from .report import Coverage, Engine, Gap, Provenance, SourceRelation, Status

LIMITATIONS = (
    "Observations apply to the supplied snapshot and its declared population.",
    "Completeness is caller-declared. Missing matches or keys in a partial extract do not establish production loss.",
    "Comparator differences are evidence about the supplied inputs and assumptions.",
    "The grammar checks rewrite eligibility. Use only trusted local inputs within the host's execution boundary.",
)


def read_result(connection, sql: str) -> TableResult:
    cursor = connection.execute(sql)
    return TableResult(
        tuple(Column(name, str(kind)) for name, kind, *_ in cursor.description),
        tuple(cursor.fetchall()),
    )


def make_native_report(sql: str) -> NativeReport:
    coverage = dict.fromkeys(("parse", "binding", "execution", "instrumentation"), Coverage.NOT_ASSESSED)
    coverage.update(translation=Coverage.NOT_APPLICABLE, cross_engine_comparison=Coverage.NOT_APPLICABLE)
    return NativeReport(
        Status.FAILED, coverage, "duckdb", Engine("sqlglot", version("sqlglot")),
        Provenance(version("tracesql"), "duckdb-native-1", sha256(sql.encode("utf-8")).hexdigest(),
                   "Exact UTF-8 SQL with no normalization"),
        LIMITATIONS, execution_engine=Engine("duckdb", duckdb.__version__),
    )


def run_native(sql: str, snapshot: Snapshot, business_key: str, *, comparator: Comparator | None = None) -> NativeReport:
    """Return a native report for one trusted, synthetic or approved local snapshot."""
    report = make_native_report(sql)
    coverage = report.coverage

    def stop(status, code, detail):
        return replace(report, status=status, gaps=(Gap(code, detail=detail),))

    try:
        if not sql.strip():
            raise Rejected("Provide a native SQL statement.")
        identifier(business_key)
        relations, provenance = validate_snapshot(snapshot)
        schemas = {relation.name: {col.name: col.logical_type for col in relation.columns} for relation in relations}
        plan = plan_sql(sql, business_key, schemas)
        coverage.update(parse=Coverage.COMPLETE, binding=Coverage.COMPLETE)
        comparator = validate_comparator(comparator, plan)
    except Rejected as error:
        return stop(Status.REJECTED, "invalid_native_input", str(error))
    except (Malformed, Unparsed) as error:
        coverage.update(parse=Coverage.UNSUPPORTED, instrumentation=Coverage.UNSUPPORTED)
        return replace(report, status=Status.UNSUPPORTED, gaps=(native_gap(error, "unsupported_native_query", sql),))
    except Unsupported as error:
        coverage["parse"] = Coverage.COMPLETE if error.parsed else Coverage.UNSUPPORTED
        coverage["instrumentation"] = Coverage.UNSUPPORTED
        return stop(Status.UNSUPPORTED, "unsupported_native_query", str(error))

    try:
        with duckdb.connect(":memory:", config={"threads": "1", "enable_external_access": "false"}) as connection:
            materialize(connection, relations)
            connection.execute("BEGIN TRANSACTION READ ONLY")
            for relation in relations:
                materialized = read_result(connection, f"SELECT * FROM {identifier(relation.name)}")
                if materialized.columns != relation.columns or Counter(materialized.rows) != Counter(relation.rows):
                    raise Mismatch("Materialized input does not match the declared typed population.")
            statements = connection.extract_statements(sql)
            if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
                coverage["instrumentation"] = Coverage.UNSUPPORTED
                return stop(Status.UNSUPPORTED, "engine_statement_mismatch", "DuckDB did not identify one SELECT.")
            before = read_result(connection, sql)
            coverage["execution"] = Coverage.COMPLETE
            siblings = {name: read_result(connection, query) for name, query in plan.siblings.items()}
            after = read_result(connection, sql)
            if before.columns != after.columns or (
                before.rows != after.rows if plan.ordered else Counter(before.rows) != Counter(after.rows)
            ):
                raise Mismatch("The original SQL returned a different baseline after diagnostics.")
            diagnostics = summarize(plan, before, siblings, provenance, business_key, sql, comparator)
    except Mismatch as error:
        coverage["instrumentation"] = Coverage.PARTIAL
        return stop(Status.FAILED, "native_reconciliation_failed", str(error))
    except duckdb.Error as error:
        if coverage["execution"] == Coverage.COMPLETE:
            coverage["instrumentation"] = Coverage.PARTIAL
        return stop(Status.FAILED, "native_engine_error", f"DuckDB operation failed ({type(error).__name__}).")

    coverage["instrumentation"] = Coverage.COMPLETE
    sources = tuple(SourceRelation(f"relation:{name}", name, "typed_snapshot")
                    for name in sorted({plan.left_name, plan.right_name} - {None}))
    return replace(report, status=Status.COMPLETED, native=diagnostics, source_relations=sources)


def summarize(plan, baseline, siblings, snapshot, key, sql, comparator):
    incoming = siblings["input"].rows
    before = siblings["before_filter"].rows
    retained = siblings["output"].rows
    pre_filter = tuple(row[:-1] for row in before)
    if Counter(row[:-1] for row in before if row[-1] is True) != Counter(retained):
        raise Mismatch("Three-valued predicate evaluation differs from the WHERE survivors.")
    if not plan.join_kind and Counter(row[0] for row in incoming) != Counter(row[0] for row in pre_filter):
        raise Mismatch("The pre-filter population differs from the single registered input.")
    checkpoints, flow = check_key_flow(incoming, pre_filter, retained)
    match_summary = None
    if plan.join_kind is not None:
        match_summary = count_matches(
            plan.join_kind, plan.right_name, incoming, siblings["right_input"].rows,
            siblings["partners"].rows, pre_filter,
        )
    outcomes = None
    if plan.has_predicate:
        truth = Counter(row[-1] for row in before)
        outcomes = PredicateOutcomes(truth[True], truth[False], truth[None])
    reconciliation = None
    expected_types = plan.field_types
    if plan.shape == "grouped_sum":
        expected_types = (*expected_types[:-1], "DECIMAL(38," + expected_types[-1].split(",")[1])
        reconciliation = reconcile(baseline, pre_filter, retained, comparator, snapshot.id)
    elif Counter(row[1:] for row in retained) != Counter(baseline.rows):
        raise Mismatch("Projected checkpoint rows do not reproduce the original result.")
    if tuple(col.logical_type for col in baseline.columns) != expected_types:
        raise Mismatch("Baseline logical types differ from the declared profile.")
    input_population = checkpoints[0].population
    attribution = "key_buckets_only" if input_population.null_key_rows or input_population.repeated_keys else (
        "unique_input_key"
    )
    ordering = "query_order" if plan.ordered else "canonical_row_bag"
    if not plan.ordered:
        baseline = replace(baseline, rows=tuple(sorted(baseline.rows, key=canonical)))
    return NativeDiagnostics(
        plan.shape, key, plan.left_name, snapshot, sql, baseline, True, ordering,
        checkpoints, flow, attribution, match_summary, outcomes, reconciliation,
        tuple(DiagnosticQuery(name, query) for name, query in plan.siblings.items()),
    )
