"""Export and replay the T009-B trusted synthetic cases. Run from the repository root."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import duckdb

from native_cases import CASES, FIXTURES, snapshot
from native_probe import diagnose, read_result


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def replay(script, results, ordered):
    with duckdb.connect(":memory:") as db:
        setup, queries = script.split("-- Begin observations")
        db.execute(setup)
        statements = db.extract_statements(queries)
        for index, (query, expected) in enumerate(zip(statements, results, strict=True)):
            actual = read_result(db, query)
            if actual.columns != expected.columns or Counter(actual.rows) != Counter(expected.rows):
                raise AssertionError("Export differs from recorded result")
            if ordered and index in (0, len(results) - 1) and actual.rows != expected.rows:
                raise AssertionError("Ordered baseline replay changed row order")


def export_case(name, case):
    started = perf_counter()
    with snapshot(case.setup) as db:
        report = diagnose(db, case.sql, case.key, case.comparator, case.reference)
    elapsed = perf_counter() - started
    baseline = report.pop("baseline")
    siblings = report.pop("sql")
    observations = report.pop("checkpoints")
    script = [
        f"-- {name} | Run in a fresh in-memory DuckDB session. No parameters.",
        f"-- Business key: {case.key}. Comparator: {case.comparator}.",
        case.setup, "BEGIN TRANSACTION READ ONLY;", "-- Begin observations",
        "-- Original baseline", case.sql.rstrip() + ";",
    ]
    for checkpoint, sql in siblings.items():
        script.extend([f"-- {checkpoint}", sql + ";"])
    script.extend(["-- Original baseline again", case.sql.rstrip() + ";"])
    script = "\n".join(script) + "\n"
    replay(script, [baseline, *observations.values(), baseline], report["ordered"])
    print(f"{name}: {elapsed * 1000:.2f} ms, {len(siblings)} sibling queries replayed")
    for field in ("by_group", "by_key"):
        report[field] = [[bucket, *values] for bucket, values in sorted(report[field].items(), key=lambda pair: repr(pair[0]))]
    for field in ("input", "output", "join"):
        if report[field]:
            report[field]["repeated"] = dict(sorted(report[field]["repeated"].items()))
    report.update(
        query=case.query, key=case.key, reference=case.reference,
        fixture_sha256=sha256((FIXTURES / case.query).read_bytes()),
        setup_sha256=sha256(case.setup.encode()), columns=baseline.columns,
        rows=baseline.rows if report["ordered"] else sorted(baseline.rows, key=repr),
    )
    return report, script


if __name__ == "__main__":
    output = Path("evidence/t009-b")
    output.mkdir(exist_ok=True)
    observations = {}
    for name, case in CASES.items():
        observations[name], sql = export_case(name, case)
        (output / f"{name}.sql").write_text(sql, encoding="utf-8", newline="\n")
    payload = json.dumps(observations, ensure_ascii=False, indent=2, sort_keys=True, default=str)
    (output / "observed.json").write_text(payload + "\n", encoding="utf-8", newline="\n")
