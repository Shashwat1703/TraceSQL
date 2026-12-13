"""Adversarial regressions for the reviewed generalized engine."""

from dataclasses import replace
from decimal import Decimal
import json
import subprocess
import sys

import pytest
import sqlglot

from tests.feasibility.planner_cases import relation
from tests.feasibility.test_diagnostic_planner import oracle_db, read, typed_bag
from tracesql import generalized as engine
from tracesql.csv_ingest import CsvIngestion, CsvIssue, CsvLimits, CsvSource, CsvValidation, ingest_csv
from tracesql.native_snapshot import Snapshot, validate_snapshot


DATA = Snapshot("unit", "synthetic", (
    relation("e", (("id", "VARCHAR"), ("g", "VARCHAR"), ("same", "VARCHAR"), ("m", "DECIMAL(8,2)")), (
        ("a", "x", "a", Decimal("1.20")), ("b", "x", "b", Decimal("1.20")),
        ("b", "z", "b", Decimal("1.20")), (None, None, None, None),
    )),
))
KEY = engine.BusinessKey("e", "id")
CAP = engine.PlannerLimits(report_bytes=4096)


@pytest.mark.parametrize(("types", "rows", "outcome"), [
    (("DATE",), ((None,),), None),
    (("VARCHAR",), ((None,),), "satisfied"),
    ((), (), None),
    (("VARCHAR", "VARCHAR"), (), None),
    (("VARCHAR",), (), "reference_mismatch"),
    (("DECIMAL(5,6)",), (), None),
    (("VARCHAR",), ((),), None),
])
def test_reference_schema_on_actual_csv_cli(tmp_path, types, rows, outcome):
    (tmp_path / "t.csv").write_bytes(b"k\nNA\n")
    (tmp_path / "query.sql").write_text("SELECT k FROM t", encoding="utf-8")
    manifest = {
        "snapshot_id": "unit", "population": "single-null",
        "sources": [{"relation": "t", "path": "t.csv", "null_marker": "NA",
                     "columns": [{"name": "k", "type": "VARCHAR"}]}],
        "grain": {"columns": ["k"], "null_policy": "equal",
                  "reference": {"source_id": "ref", "population": "single-null", "types": types, "rows": rows}},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "tracesql.cli", "diagnose", "query.sql", "--manifest", "manifest.json"],
                         cwd=tmp_path, capture_output=True, timeout=20)
    report = json.loads(run.stdout)
    if outcome is None:
        assert run.returncode == 2 and report["status"] == "rejected" and report["grain"] is None
        assert report["coverage"]["execution"] == "not_assessed"
    else:
        assert run.returncode == 0 and report["grain"]["outcome"] == outcome
        assert report["grain"]["reference"]["logical_types"] == list(types)
        if rows:
            assert report["grain"]["reference"]["sha256"] == (
                "b2ba2e211d773dae3471b92e6e20c8949ce6582ea473eef08eb6bf4f6b996a67"
            )


@pytest.mark.parametrize(("kind", "rows"), [
    ("DECIMAL(9,2)", ()), ("DECIMAL(8,3)", ((None,),)),
    ("DECIMAL(8,2)", ((Decimal("1.211"),),)), ("DECIMAL(8,2)", (("1.20",),)),
    ("DECIMAL(39,2)", ()), ("DECIMAL(8,2)", ((None, None),)),
])
def test_bad_python_reference_rejects_before_duckdb(kind, rows, monkeypatch):
    monkeypatch.setattr(engine, "execute", lambda *args: pytest.fail("invalid reference reached execution"))
    reference = engine.GrainReference("ref", "declared", rows, logical_types=(kind,))
    result = engine.run_generalized("SELECT m FROM e", DATA, grain=engine.Grain(("m",), "equal", reference))
    assert result.status == "rejected" and result.grain is None
    assert result.coverage["execution"] == "not_assessed"


def test_exact_python_reference_provenance_includes_schema():
    # A single NULL is matched under either schema in its own compatible query.
    def check(column, kind, value):
        ref = engine.GrainReference("ref", "declared", ((value,),), logical_types=(kind,))
        query = f"SELECT {column} AS k FROM e WHERE g = 'z'" if value is not None else f"SELECT {column} AS k FROM n"
        data = DATA if value is not None else replace(DATA, relations=(
            relation("n", (("id", "VARCHAR"), ("m", "DECIMAL(8,2)")), ((None, None),)),
        ))
        report = engine.run_generalized(query, data, grain=engine.Grain(("k",), "equal", ref))
        assert report.grain.outcome == "satisfied"
        assert report.grain.reference.logical_types == (kind,)
        return report.grain.reference

    decimal = check("m", "DECIMAL(8,2)", Decimal("1.20"))
    assert decimal == check("m", "DECIMAL(8,2)", Decimal("1.200"))
    assert check("m", "DECIMAL(8,2)", None).sha256 != check("id", "VARCHAR", None).sha256


def assert_cap(report, status, code=None):
    wire = report.to_json().encode("utf-8")
    assert wire.endswith(b"\n") and len(wire) <= CAP.report_bytes
    envelope = json.loads(wire)
    assert envelope["status"] == status and envelope["schema_version"] == "1.3"
    if code is not None:
        assert envelope["gaps"][0]["code"] == code
    return wire


@pytest.mark.parametrize("identifier", ["N" * 3000, 'A"\\' * 1000])
def test_long_unsupported_scope_fits_minimum_report_limit(identifier):
    name = identifier.replace('"', '""')
    query = f'WITH "{name}" AS (SELECT DISTINCT id FROM e) SELECT id FROM e'
    report = engine.run_generalized(query, DATA, limits=CAP)
    wire = assert_cap(report, "unsupported", "unsupported_binding")
    assert report.gaps[0].id is None and "gap_details" in report.omitted_sections
    uncapped = engine.run_generalized(query, DATA)
    _, identity = validate_snapshot(DATA)
    assert uncapped.gaps[0].code == "unsupported_binding"
    assert json.loads(wire)["snapshot_sha256"] == uncapped.snapshot_sha256 == identity.sha256
    assert wire == assert_cap(engine.run_generalized(query, DATA, limits=CAP), "unsupported", "unsupported_binding")


def test_compact_and_minimal_reductions_preserve_existing_outcome():
    def incoming(detail):
        invalid = CsvValidation(
            "failed", "x" * 7000, "synthetic", "unknown", CsvLimits(),
            issues=(CsvIssue("file_read_error", detail),),
        )
        return engine.run_csv_generalized("SELECT id FROM e", CsvIngestion(None, invalid), limits=CAP)

    compact = incoming("Unavailable")
    assert_cap(compact, "failed", "file_read_error")
    assert compact.gaps[0].detail == "Unavailable" and "ingestion" in compact.omitted_sections
    minimal = incoming("escaped \" \\ ☃" * 700)
    assert_cap(minimal, "failed", "file_read_error")
    assert minimal.gaps[0].detail is None and "gap_details" in minimal.omitted_sections
    assert json.loads(minimal.to_json())["snapshot_sha256"] is None
    large = replace(DATA, relations=(
        relation("e", (("id", "VARCHAR"),), tuple(("\"\\☃" * 300,) for _ in range(25))),
    ))
    completed = engine.run_generalized("SELECT id FROM e", large, limits=CAP)
    assert_cap(completed, "completed")
    assert completed.baseline_verification == "verified" and completed.baseline_rows == 25
    assert "baseline" in completed.omitted_sections and completed.scopes


def test_minimal_csv_report_retains_validated_snapshot_digest(tmp_path):
    path = tmp_path / "events.csv"
    path.write_bytes(b"id\na\n")
    dataset = ingest_csv((CsvSource("e", path, DATA.relations[0].columns[:1], "NA"),),
                         snapshot_id="csv", population="Synthetic input")
    name = "N" * 3000
    sql = f'WITH "{name}" AS (SELECT DISTINCT id FROM e) SELECT id FROM e'
    capped = engine.run_csv_generalized(sql, dataset, limits=CAP)
    uncapped = engine.run_csv_generalized(sql, dataset)
    wire = assert_cap(capped, "unsupported", "unsupported_binding")
    assert "gap_details" in capped.omitted_sections
    assert uncapped.gaps[0].code == "unsupported_binding"
    _, identity = validate_snapshot(dataset.snapshot)
    assert json.loads(wire)["snapshot_sha256"] == uncapped.snapshot_sha256 == identity.sha256


@pytest.mark.parametrize(("modifier", "ast_flag"), [("MATERIALIZED", True), ("NOT MATERIALIZED", False)])
def test_materialization_modifiers_fail_closed_with_execution_spy(modifier, ast_flag, monkeypatch):
    ordinary = "WITH a AS (SELECT id FROM e) SELECT id FROM a"
    assert engine.run_generalized(ordinary, DATA).baseline.rows.count(("b",)) == 2
    sql = f"WITH a AS {modifier} (SELECT id FROM e) SELECT id FROM a"
    assert sqlglot.parse_one(sql, read="duckdb").args["with_"].expressions[0].args["materialized"] is ast_flag
    monkeypatch.setattr(engine, "execute", lambda *args: pytest.fail("modified CTE reached execution"))
    result = engine.run_generalized(sql, DATA)
    assert result.status == "unsupported" and result.gaps[0].code == "unsupported_binding"


def test_selection_is_independent_of_executed_siblings(monkeypatch):
    calls = []
    execute = engine.execute

    def spy(plan, queries, *args):
        calls.append(tuple(query.id for query in queries))
        return execute(plan, queries, *args)

    monkeypatch.setattr(engine, "execute", spy)
    limits = engine.PlannerLimits(sibling_queries=1)
    sql = "SELECT id FROM e"
    both = ("query/source", "query/output")
    def run(selection):
        return engine.run_generalized(sql, DATA, checkpoints=selection, limits=limits)

    for selection, expected in ((None, both), (both[:1], both[:1]), (both, both), ((), ()),
                                (("query/output", *both), both)):
        result = run(selection)
        assert result.status == "completed" and tuple(item.id for item in result.checkpoints) == expected
        assert result.baseline_verification == "verified"
    assert calls == [(("", "source"),)] * 5
    assert run(("query/unknown",)).gaps[0].code == "invalid_input"
    assert run(("query/source",) * 257).gaps[0].code == "budget_checkpoint_selection"
    assert run(("x" * (limits.sql_chars + 33),)).gaps[0].code == "invalid_input"
    too_many = engine.run_generalized("WITH a AS (SELECT id FROM e) SELECT id FROM a", DATA,
                                      limits=limits, checkpoints=())
    assert too_many.gaps[0].code == "budget_sibling_queries" and len(calls) == 5


@pytest.mark.parametrize(("projection", "column"), [
    ("id, g", "id"), ("id AS ticket, g", "ticket"), ("g, id", "id"),
    ("g", None), ("id AS a, id AS b", None), ("g, SUM(m) AS total", None),
])
def test_projection_identity_and_occurrence_buckets(projection, column):
    group = " GROUP BY g" if "SUM" in projection else ""
    report = engine.run_generalized(f"SELECT {projection} FROM e{group}", DATA, business_key=KEY)
    assert report.status == "completed"
    evidence = report.checkpoints[-1].business_key
    if column is None:
        assert evidence is None and report.checkpoints[-1].attribution == "unavailable"
    else:
        assert evidence.column == column
        assert [(item.key, item.before, item.after) for item in evidence.observations] == [
            ("a", 1, 1), ("b", 2, 2),
        ]
        assert (evidence.null_bucket.before, evidence.null_bucket.after) == (1, 1)


@pytest.mark.parametrize("other", ["g", "same"])
def test_output_key_slot_fault_is_detected_even_when_column_values_match(other, monkeypatch):
    binding = engine.bind

    def mutate(*args):
        plan = binding(*args)
        return replace(plan, scopes=(replace(plan.scopes[0], output_key_index=1),))

    monkeypatch.setattr(engine, "bind", mutate)
    result = engine.run_generalized(f"SELECT id, {other} FROM e", DATA, business_key=KEY)
    assert result.status == "failed" and result.gaps[0].code == "verification_failed"
    assert result.baseline_verification == "verified" and result.checkpoints == ()


def test_review_ledger_quoted_cte_pruned_dependency_and_exact_cancellation():
    magnitude = "9" * 34
    events = (("a", "x", Decimal(f"-{magnitude}.11")), ("b", "x", Decimal(f"{magnitude}.10")),
              ("b", "z", Decimal("0.00")), (None, None, None))
    mapping = (("x", "Y"), ("x", "Y"), ("z", "N"), (None, "Y"))
    data = Snapshot("review-replay", "Synthetic partial ledger population", (
        relation("e", (("id", "VARCHAR"), ("g", "VARCHAR"), ("m", "DECIMAL(38,2)")), events),
        relation("d", (("g", "VARCHAR"), ("flag", "VARCHAR")), mapping),
        relation("p", (("flag", "VARCHAR"),), (("Y",),)),
    ), "partial")
    sql = """
        WITH "F""low"(k,b,amt) AS (SELECT id,g,m FROM e), spare AS (SELECT g FROM d)
        SELECT l.b, SUM(l.amt) AS n
        FROM "f""LOW" l LEFT JOIN d ON d.g=l.b INNER JOIN p ON p.flag=d.flag GROUP BY l.b
    """
    x_matches = (events[0] + mapping[0], events[0] + mapping[1],
                 events[1] + mapping[0], events[1] + mapping[1])
    expected = {
        'cte:F"low/source': (("e.id", "e.g", "e.m"), events),
        'cte:F"low/output': (("k", "b", "amt"), events),
        "query/source": (("l.k", "l.b", "l.amt"), events),
        "query/right:1": (("d.g", "d.flag"), mapping),
        "query/right:2": (("p.flag",), (("Y",),)),
        "query/join:1": (("l.k", "l.b", "l.amt", "d.g", "d.flag"),
                         (*x_matches, events[2] + mapping[2], events[3] + (None, None))),
        "query/join:2": (("l.k", "l.b", "l.amt", "d.g", "d.flag", "p.flag"),
                         tuple(row + ("Y",) for row in x_matches)),
    }
    report = engine.run_generalized(sql, data, business_key=KEY, grain=engine.Grain(("b",)))
    target = (("x", Decimal("-0.02")),)
    assert report.status == "completed" and report.baseline.rows == target
    assert report.checkpoints[-2].rows == 4 and report.checkpoints[-1].business_key is None
    assert {q.id for q in report.diagnostic_sql} == set(expected)
    with oracle_db(data) as db:
        db.execute("CREATE TABLE oracle(g VARCHAR, m DECIMAL(38,2), copies INTEGER)")
        db.executemany("INSERT INTO oracle VALUES (?, ?, ?)", [
            (*event[1:], copies) for event, copies in zip(events, (2, 2, 0, 0), strict=True)
        ])
        assert read(db, "SELECT g,SUM(m) FROM oracle,range(copies::BIGINT) WHERE copies>0 GROUP BY g")[1] == target
        assert read(db, sql)[1] == target
        for query in report.diagnostic_sql:
            (names, rows) = expected[query.id]
            schema, actual = read(db, query.sql)
            kinds = tuple("DECIMAL(38,2)" if name in {"amt", "e.m", "l.amt"} else "VARCHAR" for name in names)
            assert schema == tuple(zip(names, kinds, strict=True))
            assert typed_bag(rows) == typed_bag(actual)
        assert read(db, sql)[1] == target
    hidden = engine.run_generalized(sql, data, business_key=KEY, checkpoints=())
    assert hidden.baseline.rows == target and hidden.hidden_checkpoints == 9
    assert hidden.coverage["checkpoints"] == "complete" and hidden.diagnostic_sql == ()
