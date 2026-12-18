"""Build from the distributable inputs and compare every web resource byte."""

from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile


def test_fresh_wheel_contains_web_application(tmp_path):
    repo = Path(__file__).resolve().parents[2]
    source = tmp_path / "source"
    source.mkdir()
    for filename in ("README.md", "pyproject.toml"):
        shutil.copy2(repo / filename, source)
    for folder in ("src", "examples"):
        shutil.copytree(repo / folder, source / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    output = tmp_path / "wheel"
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
                    "--no-build-isolation", "-w", str(output), str(source)], check=True)
    wheel, = output.glob("*.whl")
    with ZipFile(wheel) as archive:
        for folder, prefix in [
            ("src/tracesql/web", "tracesql/web"),
            ("examples/debugger", "tracesql/web/debugger_fixtures"),
            ("examples/static/reports", "tracesql/web/fixtures"),
        ]:
            directory = source / folder
            for path in directory.rglob("*"):
                if path.is_file():
                    name = prefix + "/" + path.relative_to(directory).as_posix()
                    assert archive.read(name) == path.read_bytes(), name
        assert archive.read("tracesql/web/examples/parcel_scorecard.sql") == (
            source / "examples/static/parcel_scorecard.sql").read_bytes()
    print("Fresh wheel SHA-256", sha256(wheel.read_bytes()).hexdigest())
