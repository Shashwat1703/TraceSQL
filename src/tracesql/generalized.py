"""Public trusted-local diagnostic interface for typed snapshots and CSV ingestion."""

from dataclasses import replace
from hashlib import sha256
from importlib.metadata import version

import duckdb

from .csv_ingest import CsvIngestion
from .native_metrics import Mismatch
from .native_report import DiagnosticQuery
from .native_snapshot import Rejected, Snapshot, canonical, validate_snapshot
from .native_sql import Unparsed, Unsupported
from .syntax import Malformed, native_gap
from .planner_execute import BaselineMismatch, execute
from .planner_grain import Grain, GrainReference, assess_grain, check_reference_schema, limit_grain, validate_grain
from .planner_limits import CEILINGS, BudgetExceeded, PlannerLimits, bound, validate_limits
from .planner_queries import checkpoint_id, generate, plan_checkpoints, scope_id
from .planner_report import (
    LIMITATIONS, CheckpointEvidence, Contribution, ContributionEvidence, EvidenceBudget, GeneralizedReport,
    MatchEvidence, ScopeEvidence, ScopeInput, fit_report, retained_amount, summarize_keys,
)
from .planner_sql import OUTPUT, BusinessKey, ScopeUnsupported, bind, identifier_key, parse
from .planner_verify import VerifiedCheckpoint, verify_scope
from .report import Coverage, Engine, Gap, Provenance, SourceRelation, Status

__all__ = ("BusinessKey", "GeneralizedReport", "Grain", "GrainReference", "PlannerLimits",
           "run_csv_generalized", "run_generalized")
PROFILE = "duckdb-generalized-1"
MAX_SELECTION_IDS = 256


def make_report(sql: str = "") -> GeneralizedReport:
    coverage = dict.fromkeys(("parse", "binding", "execution", "checkpoints", "attribution",
                              "grain", "ingestion", "presentation"), Coverage.NOT_ASSESSED)
    coverage.update(comparator=Coverage.UNSUPPORTED, cross_engine_comparison=Coverage.NOT_APPLICABLE)
    digest = None
    if isinstance(sql, str) and len(sql) <= CEILINGS.sql_chars:
        try:
            digest = sha256(sql.encode("utf-8")).hexdigest()
        except UnicodeEncodeError:
            pass
    return GeneralizedReport(
        Status.FAILED, coverage, "duckdb", Engine("sqlglot", version("sqlglot")),
        Provenance(version("tracesql"), PROFILE, digest, "Exact UTF-8 SQL with no normalization"), LIMITATIONS,
        execution_engine=Engine("duckdb", duckdb.__version__),
    )


def run_generalized(
    sql: str, snapshot: Snapshot, *, business_key: BusinessKey | None = None, grain: Grain | None = None,
    checkpoints: tuple[str, ...] | None = None, limits: PlannerLimits = PlannerLimits(),
) -> GeneralizedReport:
    """Verify a typed snapshot and return bounded v1.3 evidence."""
    return _run(sql, snapshot, business_key, grain, checkpoints, limits, make_report(sql))


def run_csv_generalized(
    sql: str, dataset: CsvIngestion, *, business_key: BusinessKey | None = None, grain: Grain | None = None,
    checkpoints: tuple[str, ...] | None = None, limits: PlannerLimits = PlannerLimits(),
) -> GeneralizedReport:
    """Run the same engine after atomic CSV validation, including ingestion evidence."""
    validation = dataset.validation
    report = replace(make_report(sql), ingestion=validation, ingestion_outcome=validation.outcome,
                     snapshot_sha256=validation.typed_snapshot_sha256)
    if dataset.snapshot is None or validation.outcome != "accepted":
        issues = tuple(Gap(issue.code, detail=issue.detail) for issue in validation.issues)
        status = Status.FAILED if validation.outcome == "failed" else Status.REJECTED
        report = replace(report, status=status, gaps=issues or (Gap("csv_snapshot_unavailable"),),
                         coverage=report.coverage | {"ingestion": Coverage.PARTIAL})
        try:
            validate_limits(limits)
        except Rejected as error:
            return fit_report(replace(report, status=Status.REJECTED,
                                      gaps=(Gap("invalid_input", detail=str(error)),)), PlannerLimits().report_bytes)
        return fit_report(report, limits.report_bytes)
    report.coverage["ingestion"] = Coverage.COMPLETE
    return _run(sql, dataset.snapshot, business_key, grain, checkpoints, limits, report)


def validate_inputs(snapshot, key, grain, selection, limits):
    bound(limits, "source_relations", len(snapshot.relations))
    bound(limits, "source_rows", sum(len(relation.rows) for relation in snapshot.relations))
    for label in (snapshot.id, snapshot.population):
        if not isinstance(label, str):
            raise Rejected("Provide textual snapshot labels.")
        bound(limits, "text_chars", len(label))
    for relation in snapshot.relations:
        bound(limits, "columns", len(relation.columns))
        bound(limits, "checkpoint_rows", len(relation.rows))
        for name in (relation.name, *(col.name for col in relation.columns)):
            if not isinstance(name, str):
                raise Rejected("Provide textual relation and column labels.")
            bound(limits, "text_chars", len(name))
        for row in relation.rows:
            bound(limits, "columns", len(row))
            for value in row:
                if isinstance(value, str):
                    bound(limits, "text_chars", len(value))
                    value.encode("utf-8")
    if key is not None:
        for name in (key.relation, key.column):
            if not isinstance(name, str) or not name:
                raise Rejected("Provide a source relation and VARCHAR business-key column.")
            bound(limits, "text_chars", len(name))
    if grain is not None:
        validate_grain(grain, limits)
    if selection is not None:
        if len(selection) > MAX_SELECTION_IDS:
            raise BudgetExceeded("checkpoint_selection", MAX_SELECTION_IDS)
        # The declared CTE name comes from the original SQL. Allow the ID prefix and stage suffix.
        if any(not isinstance(item, str) or not 0 < len(item) <= limits.sql_chars + 32 for item in selection):
            raise Rejected("Use nonempty checkpoint IDs within the SQL length budget plus 32 characters.")


def _run(sql, snapshot, key, grain, selection, limits, report):
    def stop(status, code, detail, identifier=None):
        return fit_report(replace(report, status=status, gaps=(Gap(code, detail=detail, id=identifier),)), report_limit)

    report_limit = PlannerLimits().report_bytes
    phase = "parse"
    try:
        validate_limits(limits)
        report_limit = limits.report_bytes
        report = replace(report, limits=limits)
        if not isinstance(sql, str):
            raise Rejected("Provide a UTF-8 SQL statement.")
        bound(limits, "sql_chars", len(sql))
        sql.encode("utf-8")
        validate_inputs(snapshot, key, grain, selection, limits)
        relations, provenance = validate_snapshot(snapshot)
        if report.ingestion is not None and report.snapshot_sha256 != provenance.sha256:
            return stop(Status.FAILED, "snapshot_provenance_mismatch", "The validated CSV snapshot identity differs.")
        report = replace(report, snapshot=provenance, snapshot_sha256=provenance.sha256)
        tree = parse(sql, limits)
        report.coverage["parse"] = Coverage.COMPLETE
        phase = "binding"
        plan = bind(sql, tree, relations, key, limits)
        report.coverage["binding"] = Coverage.COMPLETE
        if grain is not None:
            check_reference_schema(grain, plan.scopes[-1].columns)
        graph = plan_checkpoints(plan)
        available = {step.id for step in graph}
        selected = available if selection is None else set(selection)
        if selected - available:
            raise Rejected("A checkpoint ID does not belong to this query. Inspect the checkpoint plan.")
        queries = generate(plan, limits)
        phase = "execution"
        execution = execute(plan, queries, relations, limits)
        report.coverage["execution"] = Coverage.COMPLETE
        report = replace(report, baseline_verification="verified", baseline_rows=len(execution.baseline.rows))
        phase = "verification"
        return fit_report(assemble(report, plan, graph, selected, queries, execution, key, grain, limits), report_limit)
    except BudgetExceeded as error:
        return stop(Status.REJECTED, f"budget_{error.name}", str(error))
    except Rejected as error:
        return stop(Status.REJECTED, "invalid_input", str(error))
    except UnicodeEncodeError:
        return stop(Status.REJECTED, "invalid_encoding", "Provide UTF-8 SQL and text values.")
    except (Malformed, Unparsed) as error:
        report.coverage["parse"] = Coverage.UNSUPPORTED
        return fit_report(replace(report, status=Status.UNSUPPORTED,
                                  gaps=(native_gap(error, "parse_failed", sql),)), report_limit)
    except Unsupported as error:
        report.coverage[phase] = Coverage.UNSUPPORTED
        report.coverage["checkpoints"] = Coverage.UNSUPPORTED
        identifier = scope_id(error.scope) if isinstance(error, ScopeUnsupported) else None
        return stop(Status.UNSUPPORTED, f"unsupported_{phase}", str(error), identifier)
    except BaselineMismatch:
        report = replace(report, baseline_verification="failed")
        return stop(Status.FAILED, "baseline_mismatch", "The baseline schema or repeated row bag did not verify.")
    except Mismatch:
        return stop(Status.FAILED, "verification_failed", "A typed input or diagnostic checkpoint did not verify.")
    except duckdb.OutOfMemoryException:
        return stop(Status.REJECTED, "engine_memory_limit", "DuckDB could not complete within its memory configuration.")
    except duckdb.InterruptException:
        return stop(Status.REJECTED, "engine_statement_interrupted", "DuckDB interrupted a diagnostic statement.")
    except duckdb.Error:
        return stop(Status.FAILED, "engine_execution_failed", "DuckDB could not complete the admitted SQL.")


def assemble(report, plan, graph, selected, queries, execution, key, grain, limits):
    baseline = execution.baseline
    budget = EvidenceBudget(limits.key_evidence)
    by_id = {query.id: query for query in queries}
    visible, contributions, scopes = [], [], []
    attribution = set()
    grain_result = assess_grain(grain, baseline, plan.scopes[-1]) if grain is not None else None
    for scope in plan.scopes:
        sid = scope_id(scope.id)
        inputs = tuple(ScopeInput(source.alias, scope_id(source.name) if source.cte else f"relation:{source.name}")
                       for source in scope.inputs)
        used = scope.id in plan.active
        scopes.append(ScopeEvidence(sid, scope.id or None, inputs, tuple(map(scope_id, scope.dependencies)),
                                    scope.columns, "verified" if used else "unused"))
        if not used:
            continue
        output = baseline if scope.id == OUTPUT else execution.siblings[scope.id, "output"]
        checks, matches, where, aggregation = verify_scope(scope, execution.materialized, execution.siblings, by_id,
                                                           output, limits)
        for check in checks:
            identifier = checkpoint_id(scope.id, check.stage)
            available = check.key_index is not None
            attribution.add(available)
            if identifier not in selected:
                continue
            keys = summarize_keys(check, budget)
            kind, _, ordinal = check.stage.partition(":")
            match = None
            if kind == "join":
                position = int(ordinal)
                join = scope.joins[position - 1]
                summary = matches[position]
                counts, omitted = (None, 0) if summary.by_key is None else budget.take(summary.by_key)
                match = MatchEvidence(join.kind, checkpoint_id(scope.id, f"right:{position}"), summary.distribution,
                                      summary.left_null_join_rows, summary.right_null_join_rows, counts, omitted)
            visible.append(CheckpointEvidence(
                identifier, check.result.columns, len(check.result.rows),
                "business_key_buckets" if available else "unavailable", keys,
                match, where if kind == "where" else None,
            ))
        output_id = checkpoint_id(scope.id, "output")
        if aggregation is not None and output_id in selected:
            groups, omitted_groups = budget.take(aggregation.by_group)
            by_key = aggregation.contribution_by_key_and_group
            pairs, omitted_pairs = (None, 0) if by_key is None else budget.take(by_key)
            contributions.append(ContributionEvidence(
                sid, output_id, scope.columns[:-1], scope.columns[-1],
                tuple(Contribution(group, retained_amount(value)) for group, value in groups),
                None if pairs is None else tuple(Contribution(group, retained_amount(value), k)
                                                 for (k, group), value in pairs),
                omitted_groups, omitted_pairs,
            ))
    coverage = report.coverage | {"checkpoints": Coverage.COMPLETE}
    coverage["attribution"] = (Coverage.NOT_APPLICABLE if key is None else
                              Coverage.COMPLETE if attribution == {True} else
                              Coverage.PARTIAL if True in attribution else Coverage.UNSUPPORTED)
    coverage["grain"] = Coverage.COMPLETE if grain_result is not None else Coverage.NOT_APPLICABLE
    if grain_result is not None:
        grain_result = limit_grain(grain_result, budget)
    source_population = None
    if key is not None:
        source = next(result for name, result in execution.materialized.items()
                      if identifier_key(name) == identifier_key(key.relation))
        key_index = next(i for i, col in enumerate(source.columns)
                         if identifier_key(col.name) == identifier_key(key.column))
        source_population = summarize_keys(VerifiedCheckpoint("registered", source, key_index, None), budget)
    sources = tuple(SourceRelation(f"relation:{name}", name, "typed_snapshot") for name in execution.materialized)
    coverage["presentation"] = Coverage.PARTIAL if budget.omitted else Coverage.COMPLETE
    sql = tuple(DiagnosticQuery(checkpoint_id(q.scope, q.stage), q.sql) for q in queries
                if checkpoint_id(q.scope, q.stage) in selected)
    return replace(
        report, status=Status.COMPLETED, coverage=coverage,
        baseline=replace(baseline, rows=tuple(sorted(baseline.rows, key=canonical))),
        source_relations=sources, source_key=None if key is None else (key.relation, key.column),
        source_key_population=source_population, scopes=tuple(scopes), checkpoint_plan=graph,
        checkpoints=tuple(visible), diagnostic_sql=sql, contributions=tuple(contributions), grain=grain_result,
        hidden_checkpoints=len(graph) - len(selected), omitted_evidence_items=budget.omitted,
    )
