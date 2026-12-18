"""Run explicitly under the proposed unprivileged Linux service identity and cgroup."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from tracesql.web import public_supervisor as worker

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="requires the actual Linux service boundary")


def execute(command, data=b"", seconds=worker.JOB_SECONDS):
    return worker.supervise(command, data, monotonic() + seconds, Event())


def probe(code):
    # Only this offline test harness selects a command. HTTP jobs supply JSON on stdin.
    return worker.sandbox_command()[:-2] + ["-c", code]


def test_kernel_denials_and_report_recovery(tmp_path, monkeypatch):
    sentinel = tmp_path / "private-canary"
    sentinel.write_text("synthetic")
    monkeypatch.setenv("TRACESQL_PRIVATE_CANARY", "synthetic")
    checks = """
import errno, importlib.util, os, resource, socket
from tracesql.web.public_worker import restrict_syscalls
assert resource.getrlimit(resource.RLIMIT_AS) == (192 << 20,) * 2
assert resource.getrlimit(resource.RLIMIT_CPU) == (3, 3)
assert resource.getrlimit(resource.RLIMIT_FSIZE) == (524288, 524288)
assert resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
assert 'TRACESQL_PRIVATE_CANARY' not in os.environ
assert not any(os.path.exists(p) for p in ['/proc/self', '/sys/kernel', '/dev/sda', SENTINEL])
assert all(importlib.util.find_spec(p) is None for p in ['duckdb', '_duckdb', '_sqlite3'])
restrict_syscalls()
for denied in [socket.socket, lambda: open('/worker-write-canary', 'wb')]:
    try:
        denied()
    except OSError as exc:
        assert exc.errno in {errno.EPERM, errno.EACCES, errno.EROFS}
    else:
        raise AssertionError("prohibited capability")
print('checked')
"""
    assert execute(probe(f"SENTINEL = {str(sentinel)!r}\n" + checks)).strip() == b"checked"
    with pytest.raises(worker.WorkerUnavailable):
        execute(probe("import sys; sys.stdout.buffer.write(b'x' * 524289)"))
    with pytest.raises(TimeoutError):
        execute(probe("import time; time.sleep(20)"), seconds=.4)
    report = json.loads(execute(worker.sandbox_command(), b'{"sql":"SELECT 1"}'))
    assert report["status"] == "completed" and report["mode"] == "static"
    assert sentinel.read_text() == "synthetic"


def test_launcher_death_terminates_namespace(tmp_path):
    import select

    # The subprocess starts the real sandbox, whose Python child signals readiness on stdout.
    # pidfds identify the observed descendants even if the host later recycles their PIDs.
    marker = tmp_path / "started"
    command = probe("import time; print('ready', flush=True); time.sleep(30)")
    parent_code = ("import subprocess,sys,time; subprocess.Popen(sys.argv[1:]); time.sleep(30)")
    poller = select.poll()
    fds = []
    with marker.open("wb") as output, subprocess.Popen(
        [sys.executable, "-I", "-c", parent_code, *command], stdout=output,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) as parent:
        try:
            deadline = monotonic() + worker.JOB_SECONDS
            while not marker.read_bytes() and monotonic() < deadline:
                sleep(.03)
            assert marker.read_bytes().strip() == b"ready"
            pending = [parent.pid]
            while pending:
                pid = pending.pop()
                children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
                for child in map(int, children):
                    fd = os.pidfd_open(child)
                    fds.append(fd)
                    poller.register(fd, select.POLLIN)
                    pending.append(child)
            assert len(fds) >= 2
            parent.kill()
            parent.wait(timeout=2)
            deadline = monotonic() + 2
            live = set(fds)
            while live and monotonic() < deadline:
                for fd, _ in poller.poll(50):
                    poller.unregister(fd)
                    live.remove(fd)
            assert not live
        finally:
            parent.kill()
            for fd in fds:
                os.close(fd)


def test_public_factory_real_http_and_worker(monkeypatch):
    import uvicorn
    from tracesql.web.app import create_app
    from tracesql.web.debugger_examples import DIRECTORY

    origin = "https://shipping.example"
    monkeypatch.setenv("TRACESQL_WEB_MODE", "public-static")
    monkeypatch.setenv("TRACESQL_PUBLIC_ORIGIN", origin)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(create_app("public-static"), access_log=False, proxy_headers=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.02)
            assert server.started
            headers = {"Origin": origin, "Content-Type": "application/json"}
            route = base + "/api/static-xray/analyze"
            job = Request(route, data=b'{"sql":"SELECT * FROM synthetic_sales"}', headers=headers)
            with urlopen(job, timeout=10) as response:
                report = json.load(response)
                assert report["mode"] == "static" and report["status"] == "completed"
                assert report["findings"]
            with pytest.raises(HTTPError) as oversized:
                urlopen(Request(route, data=b"x" * 41000, headers=headers), timeout=5)
            assert oversized.value.code == 413
            with pytest.raises(HTTPError) as disabled:
                urlopen(Request(base + "/api/data-debugger/run", data=b"{}", headers=headers), timeout=5)
            assert disabled.value.code == 404
            with urlopen(base + "/data-debugger/examples/native/report", timeout=5) as response:
                assert response.read() == (DIRECTORY / "native.json").read_bytes()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()
