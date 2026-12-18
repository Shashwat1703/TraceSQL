"""Assemble a new Linux worker root from a clean CPython 3.13 wheel installation."""

import argparse
from importlib.metadata import distribution
from pathlib import Path
import re
import shutil
import subprocess
import sys
import sysconfig


def build(root):
    if sys.platform != "linux" or sys.version_info[:2] != (3, 13):
        raise SystemExit("Build on the target Linux ABI with Python 3.13.")
    root.mkdir()  # Refuse existing destinations, including the live worker root.
    stdlib = Path(sysconfig.get_path("stdlib"))
    lib = root / "usr/local/lib/python3.13"
    shutil.copytree(stdlib, lib, ignore=shutil.ignore_patterns(
        "site-packages", "dist-packages", "__pycache__", "*.pyc", "test", "tests", "ensurepip",
        "idlelib", "tkinter", "turtledemo", "_tkinter*", "sqlite3", "_sqlite3*", "dbm", "_dbm*", "_gdbm*",
        "config-*", "sitecustomize.py", "usercustomize.py",
    ))
    site = lib / "site-packages"
    for name in ("tracesql", "sqlglot"):
        dist = distribution(name)
        for entry in dist.files or ():
            path = Path(entry)
            if path.is_absolute() or ".." in path.parts:
                continue
            # METADATA supplies the engine version without wheel paths or build-machine URLs.
            metadata = path.parent.name.endswith(".dist-info") and path.name == "METADATA"
            parser = name == "sqlglot" and path.parts[0] == "sqlglot" and path.suffix != ".pyc"
            engine = (path.parent == Path("tracesql") and path.suffix == ".py"
                      and (path.stem.startswith("static") or path.stem in {"__init__", "syntax", "report"}))
            worker = path.as_posix() in {"tracesql/web/__init__.py", "tracesql/web/public_worker.py"}
            if metadata or parser or engine or worker:
                target = site / path
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(dist.locate_file(entry), target)
    if not (site / "tracesql/web/public_worker.py").is_file():
        raise SystemExit("Install the project wheel into the build environment first.")

    python = root / "usr/local/bin/python3.13"
    python.parent.mkdir(parents=True)
    shutil.copy2(Path(sys.executable).resolve(), python)
    cache = subprocess.check_output(["ldconfig", "-p"], text=True)
    match = re.search(r"^\s*libseccomp\.so\.2 .* => (/.+)$", cache, re.MULTILINE)
    if not match:
        raise SystemExit("Install native libseccomp.so.2 in the build environment.")
    seccomp = Path(match[1])
    libraries = {seccomp}
    for binary in (python, seccomp, *lib.glob("lib-dynload/*.so")):
        links = subprocess.check_output(["ldd", binary], text=True)
        if "not found" in links:
            raise SystemExit(f"Unresolved shared library for {binary.name}")
        libraries.update(Path(p) for p in re.findall(r"(?:=>\s+|^\s*)(/\S+)\s+\(", links, re.MULTILINE))
    for source in libraries:
        dest = root / source.relative_to("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    build(cli.parse_args().destination)
