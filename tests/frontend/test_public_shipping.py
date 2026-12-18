import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
from threading import Event
from time import monotonic

import pytest
from starlette.requests import Request

from tracesql.web import public_static as public, public_supervisor as worker
from tracesql.web.app import create_app
from tracesql.web.public_limits import PublicRequestLimit

ORIGIN = "https://demo.example"
REPORT = b'{"status":"completed"}'


def run_async(coroutine):
    # The browser suite owns an event loop on pytest's main thread.
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coroutine).result()


def request(chunks, *, host="192.0.2.1", headers=None):
    packets = iter(chunks)

    async def receive():
        chunk = next(packets, None)
        if chunk is None:
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.request", "body": chunk, "more_body": True}

    fields = {"origin": ORIGIN, "content-type": "application/json", **(headers or {})}
    return Request({"type": "http", "client": (host, 1),
                    "headers": [(k.encode(), v.encode()) for k, v in fields.items()]}, receive)


@pytest.fixture
def admitted(monkeypatch):
    calls = []

    def record(command, payload, deadline, cancelled):
        calls.append(bytes(payload))
        return REPORT

    monkeypatch.setattr(public, "sandbox_command", lambda: ["test-runtime"])
    monkeypatch.setattr(public, "supervise", record)
    run = public.endpoint(ORIGIN)
    calls.clear()  # Startup smoke is separate from visitor admission.
    return run, calls


@pytest.mark.parametrize("chunks,headers,status", [
    ([b"{}"], {"origin": "https://other.example"}, 403),
    ([b"{}"], {"content-encoding": "gzip"}, 415),
    ([b"{}"], {"content-type": "multipart/form-data"}, 415),
    ([b"{}"], {"content-length": "90000"}, 413),
    ([b"x" * 30000, b"x" * 12000], {}, 413),
    ([b'{"sql":"' + b"x" * 32769 + b'"}'], {}, 413),
    ([b'{"sql":"SELECT 1","file":"sample.csv"}'], {}, 422),
    ([b'{"sql":"SELECT 1","expected_grain":{}}'], {}, 422),
    ([b'{"sql":"\\ud800"}'], {}, 400),
    ([b"[" * 1500], {}, 400),
])
def test_rejected_before_launch(admitted, chunks, headers, status):
    run, calls = admitted
    assert run_async(run(request(chunks, headers=headers))).status_code == status
    assert calls == []


def test_rate_limit_and_nonqueued_work(admitted):
    run, calls = admitted

    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()

        async def slow_body():
            entered.set()
            await release.wait()
            return {"type": "http.request", "body": b'{"sql":"SELECT 1"}'}

        first = request([])
        first = Request(first.scope, slow_body)
        task = asyncio.create_task(run(first))
        await entered.wait()
        assert (await run(request([]))).status_code == 503
        release.set()
        assert (await task).body == REPORT
        for _ in range(3):
            assert (await run(request([b"bad"]))).status_code == 400
        assert (await run(request([], headers={"x-forwarded-for": "192.0.2.50"}))).status_code == 429

    run_async(exercise())
    assert calls == [b'{"sql":"SELECT 1"}']


def test_deadline_includes_slow_body(admitted, monkeypatch):
    run, calls = admitted
    monkeypatch.setattr(public, "JOB_SECONDS", .05)

    async def stalled():
        await asyncio.Future()

    assert run_async(run(Request(request([]).scope, stalled))).status_code == 504
    assert calls == []


def test_disconnect_stops_worker_before_response(admitted, monkeypatch):
    run, _ = admitted
    started, ended = Event(), Event()

    def wait_for_cancel(command, body, deadline, cancelled):
        started.set()
        assert cancelled.wait(2)
        ended.set()
        raise TimeoutError()

    monkeypatch.setattr(public, "supervise", wait_for_cancel)
    chunks = iter([{"type": "http.request", "body": b'{"sql":"SELECT 1"}'}])

    async def receive():
        return next(chunks, {"type": "http.disconnect"})

    response = run_async(run(Request(request([]).scope, receive)))
    assert response.status_code == 400 and started.is_set() and ended.is_set()


def test_front_door_releases_on_cancellation():
    async def exercise():
        started = asyncio.Event()

        async def pending(scope, receive, send):
            started.set()
            await asyncio.Future()

        limit = PublicRequestLimit(pending, maximum=1)
        sent = []

        async def send(message):
            sent.append(message)

        task = asyncio.create_task(limit({"type": "http"}, None, send))
        await started.wait()
        await limit({"type": "http"}, None, send)
        assert sent[0]["status"] == 503
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert limit.active == 0

    run_async(exercise())


def test_real_child_deadline_reap_crash_output_and_recovery(monkeypatch):
    launched = []
    handles = []
    start = subprocess.Popen

    def capture(*args, **kwargs):
        handles.extend([kwargs["stdin"], kwargs["stdout"]])
        child = start(*args, **kwargs)
        launched.append(child)
        return child

    monkeypatch.setattr(worker.subprocess, "Popen", capture)

    def execute(code, seconds=4):
        return worker.supervise([sys.executable, "-I", "-c", code], b"{}", monotonic()+seconds, Event())

    with pytest.raises(TimeoutError):
        execute("import time; time.sleep(30)", .25)
    assert launched[-1].poll() is not None
    with pytest.raises(worker.WorkerUnavailable):
        execute("raise SystemExit(3)")
    with pytest.raises(worker.WorkerUnavailable):
        execute(f"import sys; sys.stdout.buffer.write(b'x' * {worker.OUTPUT_BYTES + 1})")
    assert execute("print('ready')").strip() == b"ready"
    assert all(child.poll() is not None for child in launched)
    assert all(handle.closed for handle in handles)


def test_public_routes_and_startup_gate(admitted, monkeypatch):
    monkeypatch.setenv("TRACESQL_PUBLIC_ORIGIN", ORIGIN)
    paths = {route.path for route in create_app("public-static").routes}
    assert "/api/static-xray/analyze" in paths
    assert all(not path.startswith("/api/data-debugger") for path in paths)
    assert "/api/static-xray/analyze" not in {r.path for r in create_app("public-demo").routes}
    monkeypatch.setattr(public, "supervise", lambda *args: b'{"status":"failed"}')
    with pytest.raises(RuntimeError):
        create_app("public-static")


def test_public_previews_match_approved_examples():
    from tracesql.web.debugger_api import inspect_uploads, outline
    from tracesql.web.debugger_examples import DIRECTORY, EXAMPLES, read_example

    for slug, (title, _) in EXAMPLES.items():
        expected = read_example(slug)
        expected["title"] = title
        expected["preview"] = inspect_uploads({"files": expected.pop("files")})["files"]
        expected["outline"], _ = outline(expected["sql"], expected["profile"])
        assert json.loads((DIRECTORY / f"{slug}.preview.json").read_bytes()) == json.loads(json.dumps(expected))


def test_public_factory_and_aggregate_budgets(tmp_path, monkeypatch):
    from tracesql.web.app import create_public_app

    monkeypatch.setenv("TRACESQL_WEB_MODE", "local")
    with pytest.raises(ValueError):
        create_public_app()
    for name, value in (("cpu.max", "50000 100000"), ("pids.max", "64"), ("memory.max", "268435456")):
        (tmp_path / name).write_text(value)
    worker.check_service_limits([tmp_path])
    for name in ("cpu.max", "pids.max", "memory.max"):
        file = tmp_path / name
        value = file.read_text()
        file.write_text("max 100000" if name == "cpu.max" else "max")
        with pytest.raises(RuntimeError):
            worker.check_service_limits([tmp_path])
        file.write_text(value)

@pytest.mark.parametrize("mode,owner,directory", [
    (0o100664, 0, False), (0o40777, 0, True), (0o100755, 1000, False),
    (0o120777, 0, False), (0o104755, 0, False), (0o102755, 0, False),
    (0o010644, 0, False),
])
def test_runtime_mode_rejects_unsafe_entries(mode, owner, directory):
    from tracesql.web.runtime_integrity import check_mode

    with pytest.raises(RuntimeError):
        check_mode(mode, owner, directory)


def test_runtime_digest_covers_nested_content_and_extra_files(monkeypatch, tmp_path):
    from tracesql.web import runtime_integrity

    visited = []
    monkeypatch.setattr(runtime_integrity, "trusted_entry", lambda path, **kw: visited.append(path))
    module = tmp_path / "pkg" / "worker.py"
    module.parent.mkdir()
    module.write_bytes(b"original")
    original = runtime_integrity.image_digest(tmp_path)
    assert visited == [tmp_path, module.parent, module]
    module.write_bytes(b"modified")
    assert runtime_integrity.image_digest(tmp_path) != original
    module.write_bytes(b"original")
    (module.parent / "extra").touch()
    assert runtime_integrity.image_digest(tmp_path) != original

@pytest.mark.parametrize("flags,fs,nested,accepted", [
    ("ro", "squashfs", False, True), ("rw", "squashfs", False, False),
    ("ro", "ext4", False, False), ("ro", "erofs", True, False),
])
def test_worker_mount_policy(flags, fs, nested, accepted):
    from pathlib import PurePosixPath
    from tracesql.web.runtime_integrity import check_mount

    root = PurePosixPath("/opt/tracesql-worker")
    mounts = [f"12 1 1:2 / {root} {flags} - {fs} image ro".split()]
    if nested:
        mounts.append(f"13 12 2:3 / {root}/pkg ro - tmpfs tmpfs ro".split())
    if accepted:
        check_mount(root, mounts)
    else:
        with pytest.raises(RuntimeError):
            check_mount(root, mounts)


@pytest.mark.parametrize("factory_name", ["create_public_app", "create_app"])
def test_shipping_factory_holds_live_mode(monkeypatch, factory_name):
    from tracesql.web import app

    monkeypatch.setenv("TRACESQL_WEB_MODE", "public-static")
    with pytest.raises(ValueError, match="containment review"):
        getattr(app, factory_name)()
