"""Plan-only leaf worker probe. No service, user uploads, or execution SQL endpoint."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, sleep


SQL_BYTES = 32 * 1024
REQUEST_BYTES = 40 * 1024
OUTPUT_BYTES = 256 * 1024
MAX_STATEMENTS = 8
MAX_TOKENS = 4096
MAX_DEPTH = 32
SCENARIOS = {"warehouse": {"full": "warehouse", "changed": "changed"}, "sales": {"full": "sales"}}
WORKER = Path(__file__).resolve()


class Rejected(ValueError):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")


def bounded_read(path, maximum):
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise Rejected("byte limit")
    return data


def admit(request):
    if not isinstance(request, dict):
        raise Rejected("request object required")
    mode = request.get("mode")
    if mode == "static" and set(request) == {"mode", "sql"}:
        sql = request["sql"]
        if not isinstance(sql, str) or len(sql.encode("utf-8")) > SQL_BYTES:
            raise Rejected("static SQL byte limit or type")
    elif mode == "scenario" and set(request) == {"mode", "scenario", "variant"}:
        name, variant = request["scenario"], request["variant"]
        if not isinstance(name, str) or not isinstance(variant, str) or variant not in SCENARIOS.get(name, {}):
            raise Rejected("unknown scenario or variant")
    else:
        raise Rejected("request fields or mode")


def check_static(sql):
    from sqlglot import Dialect
    from sqlglot.errors import TokenError

    try:
        tokens = Dialect.get_or_raise("databricks").tokenize(sql)
    except TokenError as error:
        raise Rejected("static tokenization failed") from error
    if len(tokens) > MAX_TOKENS:
        raise Rejected("static token limit")
    stack = []
    pairs = {"R_PAREN": "L_PAREN", "R_BRACKET": "L_BRACKET", "R_BRACE": "L_BRACE"}
    statements = 0
    active = False
    for token in tokens:
        kind = token.token_type.name
        if kind in pairs.values():
            stack.append(kind)
            if len(stack) > MAX_DEPTH:
                raise Rejected("static delimiter depth limit")
        elif kind in pairs:
            if not stack or stack.pop() != pairs[kind]:
                raise Rejected("unbalanced static delimiters")
        if kind == "SEMICOLON":
            if active:
                statements += 1
            active = False
        else:
            active = True
    if stack:
        raise Rejected("unbalanced static delimiters")
    if statements + int(active) > MAX_STATEMENTS:
        raise Rejected("static statement limit")


def configure_engine(db):
    db.execute("SET temp_directory = ''")
    db.execute("SET enable_external_access = false")
    db.execute("SET autoinstall_known_extensions = false")
    db.execute("SET autoload_known_extensions = false")
    db.execute("SET allow_community_extensions = false")
    db.execute("SET threads = 1")
    db.execute("SET memory_limit = '64MiB'")
    db.execute("SET lock_configuration = true")


def run_scenario(name, variant):
    import duckdb
    from native_cases import CASES
    from native_probe import diagnose

    case = CASES[SCENARIOS[name][variant]]
    with duckdb.connect(":memory:") as db:
        configure_engine(db)
        db.execute(case.setup)
        db.execute("BEGIN TRANSACTION READ ONLY")
        run = diagnose(db, case.sql, case.key, case.comparator, case.reference)
    return {
        "scenario": name, "variant": variant, "execution": "live synthetic",
        "input": run["input"], "output": run["output"], "where": run["where"],
        "matches": run["matches"], "net": run["net"], "baseline_rows": run["baseline"].rows,
        "baseline_equal": run["baseline_equal"], "groups_reconciled": run["groups_reconciled"],
    }


def worker(purpose):
    # These fixed canaries are only available to the local test supervisor.
    if purpose == "timeout":
        Path("started").write_text("started", encoding="utf-8")
        sleep(30)
    if purpose == "crash":
        Path("scratch").write_text("temporary", encoding="utf-8")
        return 3
    started = process_time()
    try:
        request = json.loads(bounded_read(Path("request.json"), REQUEST_BYTES))
        admit(request)
        if purpose == "output":
            report = {"canary": "a" * (OUTPUT_BYTES + 1)}
        elif request["mode"] == "static":
            from static_probe import analyze

            check_static(request["sql"])
            report = {"analysis": analyze(request["sql"]), "duckdb_loaded": "duckdb" in sys.modules}
        else:
            report = run_scenario(request["scenario"], request["variant"])
        payload = encode({"status": "ok", "report": report, "cpu_ms": round((process_time() - started) * 1000, 2)})
        if len(payload) > OUTPUT_BYTES:
            raise Rejected("output byte limit")
    except Rejected as error:
        payload = encode({"status": "rejected", "reason": str(error)})
    Path("response.json").write_bytes(payload)
    return 0


def supervise(request, scratch, *, timeout=10, purpose="normal"):
    admit(request)
    body = encode(request)
    if len(body) > REQUEST_BYTES:
        raise Rejected("encoded request byte limit")
    start = perf_counter()
    with TemporaryDirectory(prefix="job-", dir=scratch) as folder:
        path = Path(folder)
        (path / "request.json").write_bytes(body)
        with subprocess.Popen([sys.executable, str(WORKER), purpose], cwd=path,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as child:
            try:
                child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=2)
                result = {"status": "timeout", "canary_started": (path / "started").exists()}
            else:
                if child.returncode:
                    result = {"status": "worker_error"}
                else:
                    payload = bounded_read(path / "response.json", OUTPUT_BYTES)
                    result = json.loads(payload)
                    result["response_bytes"] = len(payload)
            result["exit_code"] = child.returncode
    result["wall_ms"] = round((perf_counter() - start) * 1000, 2)
    result["cleaned"] = not path.exists()
    result["job"] = path.name
    return result


if __name__ == "__main__":
    sys.exit(worker(sys.argv[1]))
