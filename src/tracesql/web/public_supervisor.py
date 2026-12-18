"""Run one short-lived parser in a fresh, read-only mount and PID namespace."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile
from threading import Lock
from time import monotonic

from .runtime_integrity import verify_runtime

ROOT = Path("/opt/tracesql-worker")
PYTHON = "/usr/local/bin/python3.13"
OUTPUT_BYTES = 512 * 1024
JOB_SECONDS = 6
_slot = Lock()


def check_service_limits(cgroup):
    """Accept finite cgroup v2 limits at this level or a visible ancestor."""
    found = set()
    for directory in cgroup:
        for name, ceiling in (("memory.max", 512 << 20), ("pids.max", 128)):
            file = directory / name
            value = file.read_text().strip() if file.is_file() else "max"
            if value.isdecimal() and 0 < int(value) <= ceiling:
                found.add(name)
        cpu = directory / "cpu.max"
        if cpu.is_file():
            quota, period = cpu.read_text().split()
            if quota.isdecimal() and 0 < int(quota) <= int(period):
                found.add("cpu.max")
    if found != {"memory.max", "pids.max", "cpu.max"}:
        raise RuntimeError("Set service-wide cgroup v2 memory, CPU and task limits.")


def sandbox_command():
    if sys.platform != "linux" or os.geteuid() == 0:
        raise RuntimeError("Public workers require an unprivileged Linux account.")
    if (ROOT.resolve() != ROOT or not (ROOT / PYTHON.lstrip("/")).is_file()
            or not all(os.access(p, os.X_OK) for p in ("/usr/bin/prlimit", "/usr/bin/bwrap"))):
        raise RuntimeError("Install the dedicated public worker runtime and launchers.")
    verify_runtime(ROOT, os.environ.get("TRACESQL_WORKER_SHA256"))
    feedback_dir = os.environ.get("TRACESQL_FEEDBACK_DIR")
    if feedback_dir and Path(feedback_dir).resolve().is_relative_to(ROOT):
        raise RuntimeError("Keep private feedback outside the worker root.")
    mount = Path("/sys/fs/cgroup")
    membership = Path("/proc/self/cgroup").read_text().splitlines()
    relative = next((line[4:] for line in membership if line.startswith("0::/")), None)
    if relative is None or ".." in Path(relative).parts:
        raise RuntimeError("The service requires a visible, unified cgroup v2 hierarchy.")
    group = mount / relative
    if not group.is_dir() or str(os.getpid()) not in (group / "cgroup.procs").read_text().splitlines():
        raise RuntimeError("Unable to verify the service cgroup.")
    check_service_limits([path for path in (group, *group.parents) if path.is_relative_to(mount)])
    return [
        "/usr/bin/prlimit", "--as=201326592:201326592", "--cpu=3:3",
        f"--fsize={OUTPUT_BYTES}:{OUTPUT_BYTES}", "--nofile=32:32", "--core=0:0", "--",
        "/usr/bin/bwrap", "--unshare-user", "--disable-userns", "--unshare-pid",
        "--unshare-net", "--unshare-ipc", "--unshare-uts", "--die-with-parent",
        "--new-session", "--cap-drop", "ALL", "--clearenv", "--ro-bind", str(ROOT), "/",
        "--setenv", "LD_LIBRARY_PATH", "/usr/local/lib", "--chdir", "/",
        "--", PYTHON, "-I", "-B", "-m", "tracesql.web.public_worker",
    ]


class WorkerUnavailable(Exception):
    pass


def job_file():
    if sys.platform == "linux":
        return os.fdopen(os.memfd_create("tracesql-job"), "w+b")
    return TemporaryFile()


def supervise(command, payload, deadline, cancelled):
    if not _slot.acquire(blocking=False):
        raise WorkerUnavailable()
    try:
        # Anonymous files avoid pipe deadlock, named job directories and unbounded buffering.
        # prlimit also caps the kernel file size while the worker is writing.
        with job_file() as source, job_file() as result:
            source.write(payload)
            source.seek(0)
            if cancelled.is_set() or monotonic() >= deadline:
                raise TimeoutError()
            with subprocess.Popen(command, stdin=source, stdout=result, stderr=subprocess.DEVNULL,
                                  env={}, cwd=os.path.abspath(os.sep), close_fds=True) as process:
                try:
                    while True:
                        remaining = deadline - monotonic()
                        if cancelled.is_set() or remaining <= 0:
                            raise TimeoutError()
                        try:
                            code = process.wait(timeout=min(remaining, .05))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                if monotonic() >= deadline:
                    raise TimeoutError()
                if code:
                    raise WorkerUnavailable()
                result.seek(0)
                report = result.read(OUTPUT_BYTES + 1)
                if not report or len(report) > OUTPUT_BYTES:
                    raise WorkerUnavailable()
                return report
    finally:
        _slot.release()
