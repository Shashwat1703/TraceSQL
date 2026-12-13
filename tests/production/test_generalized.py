"""Golden production checks for the v1.3 engine and the original baseline."""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D
import json
import re

import pytest

from tests.feasibility.planner_cases import (
    BRANCH, BRANCH_OUTPUTS, BRANCH_REF, CHAIN, CHAIN_DATA, CHAIN_OUTPUTS, CHAIN_REF,
    ENTERPRISE, ENTERPRISE_DATA, ENTERPRISE_OUTPUTS, ENTERPRISE_REF, GRAIN, GRAIN_DATA,
    JOIN, JOIN_DATA, JOIN_KEYS, JOIN_REF, MONEY, TEXT, TOTAL, relation,
)
from tests.feasibility.test_diagnostic_planner import enterprise_oracle, oracle_db, read, typed_bag
from tracesql import generalized, planner_execute
from tracesql.generalized import BusinessKey, Grain, GrainReference, PlannerLimits, run_generalized
from tracesql.native_report import Amount, Column
from tracesql.native_snapshot import Snapshot
from tracesql.report import Coverage, Status


def check(report, id):
    return next(item for item in report.checkpoints if item.id == id)


def assert_baseline(report, dataset, sql, reference, rows):
    assert report.status == Status.COMPLETED, report.gaps
    assert report.baseline_verification == "verified"
    with oracle_db(dataset) as connection:
        columns, actual = read(connection, sql)
        assert columns == tuple((col.name, col.logical_type) for col in report.baseline.columns)
        assert typed_bag(actual) == typed_bag(report.baseline.rows) == typed_bag(rows)
        assert columns == read(connection, reference)[0]
        assert typed_bag(read(connection, reference)[1]) == typed_bag(rows)
        for query in report.diagnostic_sql:
            sibling_columns, sibling_rows = read(connection, query.sql)
            detail = check(report, query.id)
            assert sibling_columns == tuple((col.name, col.logical_type) for col in detail.columns)
            assert len(sibling_rows) == detail.rows
        after_columns, after = read(connection, sql)
        assert after_columns == columns and typed_bag(after) == typed_bag(rows)


@pytest.mark.parametrize("names", [
    {},
    {"ledger": "events", "product_map": "labels", "approvals": "authorizations", "posted": "accepted_events",
     "catalog": "codes", "mapped": "labelled", "eligible": "allowed", "permitted": "authorized",
     "filtered": "retained", "id": "event_id", "quarter": "qtr", "entity": "account", "product": "item",
     "amount": "value_exact", "flag": "label_flag", "sku": "item_code"},
], ids=("enterprise", "renamed-enterprise"))
def test_enterprise_and_renames_verify_each_full_typed_checkpoint(names):
    def name(identifier):
        return names.get(identifier, identifier)

    def translate(sql):
        return re.sub(r"'[^']*'|[A-Za-z_]\w*", lambda match: name(match.group()), sql)

    dataset = replace(ENTERPRISE_DATA, relations=tuple(
        replace(table, name=name(table.name), columns=tuple(replace(col, name=name(col.name)) for col in table.columns))
        for table in ENTERPRISE_DATA.relations
    ))
    sql = translate(ENTERPRISE)
    grain = Grain(tuple(name(col) for col in ("quarter", "entity", "product")))
    key = BusinessKey(name("ledger"), name("id"))
    report = run_generalized(sql, dataset, business_key=key, grain=grain)
    assert_baseline(report, dataset, sql, translate(ENTERPRISE_REF), ENTERPRISE_OUTPUTS["output"])
    expected = {
        (f"cte:{name(scope)}" if scope else "query") + "/" + stage: (
            tuple((".".join(name(part) for part in col.split(".")), kind) for col, kind in fields), rows,
        )
        for (scope, stage), (fields, rows) in enterprise_oracle().items()
    }
    assert {q.id for q in report.diagnostic_sql} == set(expected) - {"query/output"}
    with oracle_db(dataset) as db:
        for query in report.diagnostic_sql:
            schema, rows = read(db, query.sql)
            assert schema == expected[query.id][0]
            assert typed_bag(rows) == typed_bag(expected[query.id][1])
    assert len(report.checkpoints) == 22 and len(report.diagnostic_sql) == 20
    assert report.grain.outcome == "satisfied"
    assert report.grain.additional_group_dimensions == report.grain.missing_group_dimensions == ()
    assert check(report, f"cte:{name('mapped')}/join:1").business_key.newly_repeated_non_null == 1
    assert check(report, f"cte:{name('permitted')}/join:1").business_key.eliminated_non_null == 1
    filtered = check(report, f"cte:{name('filtered')}/where")
    assert (filtered.rows, filtered.predicate.true, filtered.predicate.false, filtered.predicate.unknown) == (3, 3, 1, 2)
    assert {row.key: row.amount for row in report.contributions[-1].by_key_and_group} == {
        "L1": Amount("value", D("10.00")), "L3": Amount("value", D("5.00")), "L6": Amount("null", None),
    }
    assert report.coverage["comparator"] == Coverage.UNSUPPORTED
    assert report.to_json() == run_generalized(sql, dataset, business_key=key, grain=grain).to_json()


@pytest.mark.parametrize(("sql", "reference", "expected", "key"), [
    (CHAIN, CHAIN_REF, CHAIN_OUTPUTS["totals"], BusinessKey("sales", "transaction_id")),
    (BRANCH, BRANCH_REF, BRANCH_OUTPUTS["paired"], BusinessKey("customers", "customer_id")),
])
def test_cte_chain_branches_aliases_unused_pruning_and_key_loss(sql, reference, expected, key):
    report = run_generalized(sql, CHAIN_DATA, business_key=key)
    assert_baseline(report, CHAIN_DATA, sql, reference, expected)
    if sql == CHAIN:
        joined = check(report, "cte:mapped/join:1").business_key
        assert [row.key for row in joined.observations if row.eliminated] == ["T2", "T4", "T5"]
        assert check(report, "cte:totals/pre_aggregation").business_key.distinct_non_null == 2
        assert check(report, "cte:totals/output").attribution == "unavailable"
    else:
        scopes = {scope.id: scope for scope in report.scopes}
        assert scopes["cte:unused"].coverage == "unused"
        assert scopes["cte:paired"].cte_dependencies == ("cte:northern", "cte:southern")
        assert check(report, "cte:shared/output").business_key.column == "cid"
        assert all('"unused"' not in query.sql for query in report.diagnostic_sql)
        paired = next(q.sql for q in report.diagnostic_sql if q.id == "cte:paired/output")
        assert paired.count('"shared"("cid", "label") AS') == 1


def test_reused_cte_twice_and_projection_does_not_restore_attribution():
    sql = """
        WITH c AS (SELECT customer_id, territory FROM customers WHERE status = 'Active'),
             lost AS (SELECT r.territory FROM c l LEFT JOIN c r ON l.customer_id = r.customer_id)
        SELECT territory AS customer_id FROM lost
    """
    reference = """
        SELECT r.territory AS customer_id FROM customers l
        LEFT JOIN customers r ON l.customer_id = r.customer_id AND r.status = 'Active'
        WHERE l.status = 'Active'
    """
    expected = (("North",),) * 4 + (("South",), (None,))
    report = run_generalized(sql, CHAIN_DATA, business_key=BusinessKey("customers", "customer_id"))
    assert_baseline(report, CHAIN_DATA, sql, reference, expected)
    assert check(report, "cte:lost/join:1").business_key.repeated_non_null == 1
    assert check(report, "cte:lost/right:1").attribution == "unavailable"
    assert check(report, "cte:lost/output").attribution == check(report, "query/output").attribution == "unavailable"
    assert report.coverage["attribution"] == Coverage.PARTIAL


@pytest.mark.parametrize("left", [True, False])
def test_two_joins_match_buckets_nulls_where_and_unchanged_aggregate(left):
    sql = JOIN if left else JOIN.replace("LEFT JOIN tags", "INNER JOIN tags")
    report = run_generalized(sql, JOIN_DATA, business_key=BusinessKey("deliveries", "delivery"))
    assert_baseline(report, JOIN_DATA, sql, JOIN_REF, (("z1", D("19.00")),))
    source, first, second, where = [check(report, f"query/{step}") for step in ("source", "join:1", "join:2", "where")]
    assert [source.rows, first.rows, second.rows, where.rows] == ([8, 10, 8, 5] if left else [8, 8, 7, 5])
    assert first.matches.distribution == ((0, 2), (1, 4), (2, 2))
    assert first.matches.left_null_join_rows == first.matches.right_null_join_rows == 1
    assert [where.predicate.true, where.predicate.false, where.predicate.unknown] == [5, 2, int(left)]
    if left:
        for stage, expected in zip((source, first, second, where), JOIN_KEYS, strict=True):
            evidence = stage.business_key
            observed = {item.key: item.after for item in evidence.observations if item.after}
            if evidence.null_bucket is not None and evidence.null_bucket.after:
                observed[None] = evidence.null_bucket.after
            assert observed == expected
    assert report.source_key_population.repeated_non_null == 1
    assert [(row.key, row.amount.value) for row in report.contributions[0].by_key_and_group] == [
        ("A", D("10.00")), ("C", D("5.00")), ("F", D("2.00")), (None, D("2.00")),
    ]


def test_all_requested_multiplicity_transitions_and_null_bucket():
    data = Snapshot("m", "Synthetic multiplicities", (
        relation("events", (("id", TEXT), ("code", TEXT)), (
            ("A", "a"), ("B", "a"), ("B", "b"), ("C", "c"), ("C", None), ("C", "d"),
            ("D", None), ("D", "d"), ("E", "c"), ("E", "c"), (None, "a"), (None, "a"),
        )),
        relation("tags", (("code", TEXT),), (("a",), ("a",), ("b",), ("b",), ("b",), ("c",), (None,))),
    ))
    sql = "SELECT e.id FROM events e JOIN tags t ON e.code = t.code"
    reference = "SELECT e.id FROM events e, tags t WHERE e.code = t.code"
    report = run_generalized(sql, data, business_key=BusinessKey("events", "id"))
    expected = (("A",),) * 2 + (("B",),) * 5 + (("C",),) + (("E",),) * 2 + ((None,),) * 4
    assert_baseline(report, data, sql, reference, expected)
    keys = check(report, "query/join:1").business_key
    assert {item.key: (item.before, item.after, item.delta) for item in keys.observations} == {
        "A": (1, 2, 1), "B": (2, 5, 3), "C": (3, 1, -2), "D": (2, 0, -2), "E": (2, 2, 0),
    }
    assert (keys.null_bucket.before, keys.null_bucket.after, keys.null_bucket.delta) == (2, 4, 2)
    assert keys.newly_repeated_non_null == keys.eliminated_non_null == 1
    assert keys.previously_repeated_non_null == 4


def test_quoted_and_case_varied_identifiers_preserve_output_spelling():
    data = Snapshot("case", "Synthetic ASCII quoted identifiers", (
        relation("Sales Feed", (("Entry ID", TEXT), ("Tag", TEXT)), (("a", "X"), ("b", None))),
        relation("Tags", (("Tag", TEXT), ("Label", TEXT)), (("X", "ok"), (None, "ignored"))),
    ))
    sql = """
        WITH "Mapped Step"("Event ID", "Name") AS (
            SELECT "X"."ENTRY ID", t.label AS Flag
            FROM "SALES feed" AS "x" LEFT JOIN TAGS T ON "X".tag = t.TAG
        ), Used AS (SELECT "event id" AS "Shown ID", NAME FROM "mAPPED step")
        SELECT "SHOWN id", nAME AS "Display Name" FROM uSED
    """
    report = run_generalized(sql, data, business_key=BusinessKey("SALES FEED", "entry id"))
    assert report.status == Status.COMPLETED, report.gaps
    with planner_execute.duckdb.connect(":memory:") as db:
        db.execute("""CREATE TABLE "Sales Feed"("Entry ID" VARCHAR, "Tag" VARCHAR);
                      INSERT INTO "Sales Feed" VALUES ('a','X'), ('b',NULL);
                      CREATE TABLE "Tags"("Tag" VARCHAR, "Label" VARCHAR);
                      INSERT INTO "Tags" VALUES ('X','ok'), (NULL,'ignored');""")
        actual = read(db, sql)
        assert actual == read(db, """
            SELECT s."Entry ID" AS "Shown ID", t."Label" AS "Display Name"
            FROM "Sales Feed" s LEFT JOIN "Tags" t ON s."Tag" = t."Tag"
        """)
        assert actual[0] == (("Shown ID", TEXT), ("Display Name", TEXT))
        assert typed_bag(actual[1]) == typed_bag((("a", "ok"), ("b", None)))
        for query in report.diagnostic_sql:
            columns, rows = read(db, query.sql)
            step = check(report, query.id)
            assert columns == tuple((col.name, col.logical_type) for col in step.columns)
            assert len(rows) == step.rows
        assert read(db, sql) == actual
    assert report.baseline.columns == (Column("Shown ID", TEXT), Column("Display Name", TEXT))
    assert check(report, "cte:Mapped Step/output").business_key.column == "Event ID"
    assert {item.id for item in report.scopes} == {"cte:Mapped Step", "cte:Used", "query"}


@pytest.mark.parametrize(("sql", "gap"), [
    ("SELECT 'unterminated FROM customers", "parse_failed"),
    ("SELECT DISTINCT customer_id FROM customers", "unsupported_binding"),
    ("SELECT random() AS unpredictable FROM customers", "unsupported_binding"),
    ("SELECT * FROM customers", "unsupported_binding"),
    ("SELECT customer_id FROM customers ORDER BY customer_id", "unsupported_binding"),
    ("WITH c AS (SELECT customer_id FROM customers) SELECT missing.customer_id FROM c", "unsupported_binding"),
    ("WITH c AS (SELECT customer_id FROM Later), Later AS (SELECT customer_id FROM customers)"
     " SELECT customer_id FROM c", "unsupported_binding"),
    ("WITH Ca AS (SELECT customer_id FROM customers), ca AS (SELECT customer_id FROM customers)"
     " SELECT customer_id FROM ca", "unsupported_binding"),
    ("WITH CUSTOMERS AS (SELECT transaction_id FROM sales) SELECT transaction_id FROM customers", "unsupported_binding"),
    ("WITH c(k,K) AS (SELECT customer_id,territory FROM customers) SELECT k FROM c", "unsupported_binding"),
    ("SELECT s.customer_id FROM sales s JOIN customers S ON s.customer_id=S.customer_id", "unsupported_binding"),
    ("SELECT customer_id FROM sales JOIN customers ON sales.customer_id=customers.customer_id", "unsupported_binding"),
    ("SELECT a.customer_id FROM (SELECT customer_id FROM customers) a", "unsupported_binding"),
    ("WITH RECURSIVE c AS (SELECT customer_id FROM customers) SELECT customer_id FROM c", "unsupported_binding"),
    ("SELECT c.customer_id FROM customers c WHERE EXISTS (SELECT s.customer_id FROM sales s"
     " WHERE s.customer_id=c.customer_id)", "unsupported_binding"),
    ('SELECT CUSTOMER_ID FROM "cústomers"', "unsupported_binding"),
    ("DELETE FROM sales", "unsupported_parse"),
])
def test_admission_fails_closed_before_engine(sql, gap, monkeypatch):
    monkeypatch.setattr(generalized, "execute", lambda *args: pytest.fail("unsupported SQL reached the engine"))
    report = run_generalized(sql, CHAIN_DATA)
    assert report.status == Status.UNSUPPORTED
    assert report.gaps[0].code == gap
    assert report.baseline_verification == "not_assessed"
    assert report.baseline is None and report.checkpoints == ()
    assert "unterminated" not in report.to_json()


def test_limits_raise_cte_and_join_counts_only_for_verified_small_population():
    data = Snapshot("limit", "Synthetic depth", (
        relation("fact", (("id", TEXT), ("code", TEXT)), (("A", "foo"), ("B", None))),
        relation("mapping", (("code", TEXT), ("flag", TEXT)), (("foo", "go"),)),
    ))
    layers = ["c0 AS (SELECT id, code FROM fact)"] + [
        f"c{i} AS (SELECT id, code FROM c{i - 1})" for i in range(1, 9)
    ]
    joins = " ".join(f"LEFT JOIN mapping t{i} ON b.code = t{i}.code" for i in range(1, 5))
    sql = "WITH " + ", ".join(layers) + " SELECT b.id, t4.flag FROM c8 b " + joins
    assert run_generalized(sql, data).gaps[0].code == "budget_ctes"
    assert run_generalized(sql, data, limits=PlannerLimits(ctes=9)).gaps[0].code == "budget_joins_per_scope"
    result = run_generalized(sql, data, limits=PlannerLimits(ctes=9, joins_per_scope=4))
    reference = "SELECT f.id, m.flag FROM fact f LEFT JOIN mapping m ON f.code=m.code"
    assert_baseline(result, data, sql, reference, (("A", "go"), ("B", None)))
    assert check(result, "query/join:4").rows == 2
    assert len(result.scopes) == 10
    with oracle_db(data) as db:
        sibling = next(query for query in result.diagnostic_sql if query.id == "query/join:4")
        schema, rows = read(db, sibling.sql)
        assert schema == (("b.id", TEXT), ("b.code", TEXT), *(
            item for i in range(1, 5) for item in ((f"t{i}.code", TEXT), (f"t{i}.flag", TEXT))
        ))
        assert typed_bag(rows) == typed_bag((("A", "foo", *("foo", "go") * 4), ("B", None, *(None,) * 8)))


@pytest.mark.parametrize(("groups", "where", "outcome", "total", "count"), [
    ((*GRAIN, "channel"), "", "violated", D("25.00"), 5),
    (GRAIN, " WHERE channel = 'Desk'", "satisfied", D("18.00"), 3),
    ((*GRAIN, "cohort"), "", "satisfied", D("25.00"), 3),
    (GRAIN[:2], "", "missing_columns", D("25.00"), 2),
])
def test_grain_and_kpi_are_independent(groups, where, outcome, total, count):
    sql = f"SELECT {', '.join(groups)}, SUM(amount) AS total FROM ledger{where} GROUP BY {', '.join(groups)}"
    report = run_generalized(sql, GRAIN_DATA, grain=Grain(GRAIN, "equal"))
    assert report.status == Status.COMPLETED
    with oracle_db(GRAIN_DATA) as db:
        _, original = read(db, sql)
        assert typed_bag(report.baseline.rows) == typed_bag(original)
    assert report.grain.outcome == outcome
    assert report.grain.additional_group_dimensions == tuple(name for name in groups if name not in GRAIN)
    assert report.grain.missing_group_dimensions == tuple(name for name in GRAIN if name not in groups)
    assert report.grain.reference is None and report.grain.absent_from_output is None
    assert sum(row[-1] for row in report.baseline.rows) == total and report.baseline_rows == count
    if outcome == "violated":
        assert report.grain.duplicates == ((("Q1", "E1", "P1"), 2), (("Q1", "E2", None), 2))


def test_typed_reference_provenance_null_policy_and_absent_vs_zero_vs_null():
    day = date(2026, 10, 1)
    data = Snapshot("amounts", "Synthetic filtered amount populations", (
        relation("ledger", (("day", "DATE"), ("group_id", TEXT), ("id", TEXT), ("state", TEXT), ("amount", MONEY)), (
            (day, "zero", "Z", "keep", D("0.00")), (day, None, "N", "keep", None),
            (day, "absent", "A", "drop", D("4.00")),
        )),
    ), "partial")
    sql = "SELECT day, group_id, SUM(amount) AS total FROM ledger WHERE state = 'keep' GROUP BY day, group_id"
    reference = GrainReference("declared-v1", "Synthetic expected groups", ((day, "zero"), (day, "absent")),
                               logical_types=("DATE", TEXT))
    result = run_generalized(sql, data, grain=Grain(("day", "group_id"), "equal", reference))
    with oracle_db(data) as db:
        assert typed_bag(read(db, sql)[1]) == typed_bag(((day, "zero", D("0.00")), (day, None, None)))
    assert result.grain.outcome == "reference_mismatch" and result.snapshot.completeness == "partial"
    assert result.grain.reference.source_id == "declared-v1"
    assert result.grain.reference.logical_types == ("DATE", TEXT)
    assert len(result.grain.reference.sha256) == 64 and (day, "absent") in result.grain.reference_rows
    assert result.grain.absent_from_output == ((day, "absent"),)
    assert result.grain.absent_from_reference == ((day, None),)
    assert {item.group[1]: item.amount for item in result.contributions[0].by_group} == {
        "zero": Amount("value", D("0.00")), None: Amount("null", None),
    }
    strict = run_generalized(sql, data, grain=Grain(("day", "group_id")))
    assert strict.grain.outcome == "violated" and strict.grain.null_combinations == (((day, None), 1),)
    assert strict.grain.absent_from_output is None
    actual_json = json.loads(result.to_json())
    assert ["2026-10-01", "absent"] in actual_json["grain"]["reference_rows"]


@pytest.mark.parametrize("empty_source", [False, True])
def test_empty_intermediate_or_source_produces_empty_grouped_output(empty_source):
    table = relation("ledger", (("id", TEXT), ("kind", TEXT), ("amount", MONEY)),
                     () if empty_source else (("A", "drop", D("2.00")),))
    data = Snapshot("empty", "Synthetic empty populations", (table,))
    sql = """
    WITH c AS (SELECT id, amount FROM ledger WHERE kind = 'keep')
    SELECT id, SUM(amount) AS total FROM c GROUP BY id
    """
    report = run_generalized(sql, data, business_key=BusinessKey("ledger", "id"), grain=Grain(("id",)))
    ref = "SELECT id, SUM(amount) AS total FROM ledger WHERE kind='keep' GROUP BY id"
    assert_baseline(report, data, sql, ref, ())
    assert check(report, "cte:c/source").rows == (0 if empty_source else 1)
    assert check(report, "cte:c/where").rows == check(report, "query/pre_aggregation").rows == 0
    assert report.baseline.columns == (Column("id", TEXT), Column("total", TOTAL))
    assert report.contributions[0].by_group == () and report.grain.outcome == "satisfied"


@pytest.mark.parametrize(("limits", "code"), [
    (PlannerLimits(sql_chars=10), "budget_sql_chars"),
    (PlannerLimits(tokens=8), "budget_tokens"),
    (PlannerLimits(syntax_depth=2), "budget_syntax_depth"),
    (PlannerLimits(source_rows=3), "budget_source_rows"),
    (PlannerLimits(source_relations=1), "budget_source_relations"),
    (PlannerLimits(columns=4), "budget_columns"),
    (PlannerLimits(sibling_queries=1), "budget_sibling_queries"),
    (PlannerLimits(sibling_sql_bytes=100), "budget_sibling_sql_bytes"),
    (PlannerLimits(checkpoint_rows=8), "budget_checkpoint_rows"),
    (PlannerLimits(retained_rows=20), "budget_retained_rows"),
    (PlannerLimits(report_bytes=100), "invalid_input"),
])
def test_job_budget_categories_are_structured(limits, code):
    report = run_generalized(JOIN, JOIN_DATA, limits=limits)
    assert report.status == Status.REJECTED
    assert report.gaps[0].code == code
    assert report.baseline is None and report.checkpoints == ()


def test_selection_and_evidence_limits_preserve_stage_verification(monkeypatch):
    called = []
    execute = generalized.execute

    def record(plan, queries, *args):
        called.append(tuple(q.id for q in queries))
        return execute(plan, queries, *args)

    monkeypatch.setattr(generalized, "execute", record)
    full = run_generalized(JOIN, JOIN_DATA, business_key=BusinessKey("deliveries", "delivery"))
    selected = run_generalized(JOIN, JOIN_DATA, business_key=BusinessKey("deliveries", "delivery"),
                               checkpoints=("query/join:2", "query/pre_aggregation"), limits=PlannerLimits(key_evidence=2))
    assert called[0] == called[1] and len(called[1]) == 6
    assert full.checkpoint_plan == selected.checkpoint_plan
    assert [step.id for step in selected.checkpoints] == ["query/join:2", "query/pre_aggregation"]
    assert selected.diagnostic_sql[0].id == "query/join:2" and len(selected.diagnostic_sql) == 1
    assert selected.hidden_checkpoints == len(full.checkpoints) - 2
    assert selected.omitted_evidence_items > 0 and selected.coverage["presentation"] == Coverage.PARTIAL
    assert selected.coverage["checkpoints"] == Coverage.COMPLETE
    assert check(selected, "query/join:2").business_key.distinct_non_null == 4
    assert len(check(selected, "query/join:2").business_key.observations) == 2
    assert selected.source_key_population.observations == ()
    assert run_generalized(JOIN, JOIN_DATA, checkpoints=("invalid",)).status == Status.REJECTED


def test_report_omission_is_deterministic_and_keeps_verification_status():
    options = dict(limits=PlannerLimits(report_bytes=4096), business_key=BusinessKey("ledger", "id"))
    report = run_generalized(ENTERPRISE, ENTERPRISE_DATA, **options)
    assert report.status == Status.COMPLETED and report.baseline_verification == "verified"
    assert report.baseline_rows == 3 and report.snapshot_sha256
    assert report.coverage["presentation"] == Coverage.PARTIAL and report.coverage["checkpoints"] == Coverage.COMPLETE
    assert report.baseline is None and report.checkpoints == () and "baseline" in report.omitted_sections
    assert len(report.to_json().encode("utf-8")) <= 4096
    assert report.to_json() == run_generalized(ENTERPRISE, ENTERPRISE_DATA, **options).to_json()
    assert "timing" not in json.loads(report.to_json())


@pytest.mark.parametrize(("sql", "id", "mutate"), [
    (JOIN, ("", "join:1"), lambda sql: sql.replace("LEFT JOIN", "INNER JOIN")),
    (JOIN, ("", "join:2"), lambda sql: f"SELECT DISTINCT * FROM ({sql})"),
    (JOIN, ("", "join:1"), lambda sql: f"""SELECT * REPLACE ('wrong' AS "t.flag") FROM ({sql})"""),
    (JOIN, ("", "where"), lambda sql: f"""SELECT * REPLACE (CAST("d.amount" AS DOUBLE) AS "d.amount") FROM ({sql})"""),
    (CHAIN, ("totals", "output"),
     lambda sql: f"""SELECT * REPLACE (CAST("total" + 1 AS DECIMAL(38,2)) AS "total") FROM ({sql})"""),
])
def test_hidden_mutated_sibling_still_fails_verification(sql, id, mutate, monkeypatch):
    generate = generalized.generate

    def change(plan, limits):
        return tuple(replace(q, sql=mutate(q.sql)) if q.id == id else q for q in generate(plan, limits))

    monkeypatch.setattr(generalized, "generate", change)
    report = run_generalized(sql, JOIN_DATA if sql == JOIN else CHAIN_DATA, checkpoints=("query/output",))
    assert report.status == Status.FAILED and report.gaps[0].code == "verification_failed"
    assert report.baseline_verification == "verified" and report.checkpoints == ()
    assert "wrong" not in report.to_json()


def test_original_statement_runs_verbatim_and_a_second_read_fault_is_detected(monkeypatch):
    connect = planner_execute.duckdb.connect
    sql = "\n/* original source */ SELECT customer_id FROM customers;\n"
    calls = []

    class RecordingConnection:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def __enter__(self):
            self.connection.__enter__()
            return self

        def __exit__(self, *args):
            return self.connection.__exit__(*args)

        def execute(self, statement):
            calls.append(statement)
            if statement == sql and calls.count(sql) == 2:
                return self.connection.execute("SELECT customer_id FROM customers WHERE status = 'Inactive'")
            return self.connection.execute(statement)

    monkeypatch.setattr(planner_execute.duckdb, "connect", lambda *a, **kw: RecordingConnection(connect(*a, **kw)))
    report = run_generalized(sql, CHAIN_DATA)
    assert calls.count(sql) == 2 and calls[-1] == sql
    assert any('AS "customers.customer_id"' in statement for statement in calls[calls.index(sql) + 1:-1])
    assert report.baseline_verification == "failed" and report.gaps[0].code == "baseline_mismatch"
    assert report.status == Status.FAILED and report.baseline is None


def test_actual_engine_overflow_is_sanitized_and_source_case_collision_rejects():
    large = D("900000000000000000000000000000000000.00")
    table = relation("ledger", (("secret_group", TEXT), ("amount", TOTAL)),
                     (("Private Label", large), ("Private Label", large)))
    data = Snapshot("overflow", "Synthetic engine range control", (table,))
    sql = "SELECT secret_group, SUM(amount) AS total FROM ledger GROUP BY secret_group"
    report = run_generalized(sql, data)
    assert report.status == Status.FAILED and report.gaps[0].code == "engine_execution_failed"
    assert "Private Label" not in report.to_json() and str(large) not in report.to_json()
    collision = replace(data, relations=(table, replace(table, name="LEDGER")))
    assert run_generalized(sql, collision).status == Status.REJECTED


def test_date_decimal_joins_and_precision_beyond_decimal_context():
    day = date(2026, 4, 1)
    high = D("99999999999999999999999999999999999.10")
    data = Snapshot("precise", "Synthetic DECIMAL and DATE inputs", (
        relation("events", (("id", TEXT), ("day", "DATE"), ("code", MONEY), ("amount", TOTAL)), (
            ("A", day, D("1.20"), high), ("B", day, D("1.20"), D("0.01")),
            ("C", None, None, D("0.15")),
        )),
        relation("dates", (("day", "DATE"),), ((day,), (None,))),
        relation("codes", (("code", MONEY),), ((D("1.20"),), (None,))),
    ))
    original = """
        SELECT e.day, SUM(e.amount) AS total FROM events e
        JOIN dates d ON e.day=d.day LEFT JOIN codes c ON e.code=c.code GROUP BY e.day
    """
    reference = """
        SELECT day, SUM(amount) AS total FROM events
        WHERE EXISTS (SELECT 1 FROM dates WHERE dates.day = events.day) GROUP BY day
    """
    report = run_generalized(original, data, business_key=BusinessKey("events", "id"))
    expected = ((day, D("99999999999999999999999999999999999.11")),)
    assert_baseline(report, data, original, reference, expected)
    assert check(report, "query/join:1").matches.left_null_join_rows == 1
    assert report.contributions[0].by_group[0].amount.value == expected[0][1]


def test_identifier_normalization_does_not_fold_unicode_to_ascii():
    # Python's Unicode lower() folds a Kelvin sign to k. DuckDB treats it as a distinct identifier.
    data = Snapshot("unicode", "Synthetic identifier control", (relation("K", (("id", TEXT),), (("x",),)),))
    report = run_generalized("SELECT id FROM K", data)
    assert report.status == Status.UNSUPPORTED and report.gaps[0].code == "unsupported_binding"
    data = Snapshot("unicode", "Synthetic identifier control", (relation("rows", (("k", TEXT),), (("x",),)),))
    report = run_generalized("SELECT k FROM rows", data, grain=Grain(("K",)))
    assert report.status == Status.COMPLETED and report.grain.missing_columns == ("K",)


def test_unsupported_distinct_inside_cte_is_localized_and_aborts_all_execution():
    sql = """
        WITH Good AS (SELECT customer_id FROM customers),
             Dedup AS (SELECT DISTINCT customer_id FROM Good)
        SELECT customer_id FROM Dedup
    """
    report = run_generalized(sql, CHAIN_DATA)
    assert report.status == Status.UNSUPPORTED and report.gaps[0].id == "cte:Dedup"
    assert report.coverage["checkpoints"] == Coverage.UNSUPPORTED
    assert report.baseline_verification == "not_assessed"
    assert report.baseline is None and report.checkpoints == ()
