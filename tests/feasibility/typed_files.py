"""Typed ingestion feasibility for small, trusted local extracts."""

import csv
import io
import json
import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import duckdb


class InputError(ValueError):
    """An extract or mapping did not meet the verified profile."""


@dataclass(frozen=True)
class Extract:
    relation: str
    path: Path
    columns: tuple[tuple[str, str], ...]
    key: str | None
    snapshot: str | None
    coverage: str | None
    null_marker: str = "__NULL__"


FIELD = r'(?:[^,"\r\n]*|"(?:[^"]|"")*")'
RECORD = re.compile(rf'{FIELD}(?:,{FIELD})*(?:\r\n|\r|\n)?')
DECIMAL_TYPE = re.compile(r"DECIMAL\(([1-9][0-9]?),([0-9]|[1-9][0-9])\)")
DECIMAL_VALUE = re.compile(r"[+-]?([0-9]+)(?:\.([0-9]+))?")
DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
TIMESTAMP = rf"{DATE} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}(?:\.[0-9]{{1,6}})?"


def identifier(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
        raise InputError(f"unsupported identifier {name!r}")
    return f'"{name}"'


def unique_names(names, kind):
    folded = set()
    for name in names:
        identifier(name)
        if name.casefold() in folded:
            raise InputError(f"ambiguous {kind}: {name}")
        folded.add(name)


def decimal_type(dtype):
    match = DECIMAL_TYPE.fullmatch(dtype)
    if match:
        precision, scale = map(int, match.groups())
        if 0 <= scale <= precision <= 38:
            return precision, scale
    raise InputError(f"unsupported type {dtype}")


def validate_manifest(extracts, required):
    unique_names(required, "required relation")
    names = [item.relation for item in extracts]
    unique_names(names, "relation")
    missing = sorted(set(required) - set(names))
    unexpected = sorted(set(names) - set(required))
    if missing or unexpected or not required:
        raise InputError(f"relation mapping mismatch: missing={missing}, unexpected={unexpected}")
    paths = [item.path.resolve() for item in extracts]
    if len(paths) != len(set(paths)):
        raise InputError("file reused across relation mappings")
    known_snapshots = {item.snapshot for item in extracts if item.snapshot}
    if len(known_snapshots) > 1:
        raise InputError("snapshot mismatch between declared extract labels")
    limitations = []
    for item in extracts:
        names = [name for name, _ in item.columns]
        if not names:
            raise InputError(f"{item.relation}: missing schema")
        unique_names(names, "column")
        if item.key is not None and item.key not in names:
            raise InputError(f"{item.relation}: unknown business key {item.key!r}")
        for _, dtype in item.columns:
            if dtype not in {"VARCHAR", "DATE", "TIMESTAMP"}:
                decimal_type(dtype)
        if item.coverage not in {None, "partial", "complete"}:
            raise InputError(f"{item.relation}: invalid coverage declaration")
        if not item.null_marker or any(char in item.null_marker for char in ',\r\n"\x00'):
            raise InputError(f"{item.relation}: invalid NULL marker")
        if item.key is None:
            limitations.append(f"{item.relation}: business key unspecified")
        if not item.snapshot:
            limitations.append(f"{item.relation}: snapshot unspecified")
        if item.coverage == "partial":
            limitations.append(f"{item.relation}: declared partial population")
        if item.coverage is None:
            limitations.append(f"{item.relation}: coverage unspecified")
    return limitations


def convert(token, dtype, marker):
    if token == marker:
        return None
    if dtype == "VARCHAR":
        return token
    if dtype == "DATE" and re.fullmatch(DATE, token):
        return date.fromisoformat(token)
    if dtype == "TIMESTAMP" and re.fullmatch(TIMESTAMP, token):
        return datetime.fromisoformat(token)
    if dtype.startswith("DECIMAL"):
        precision, scale = decimal_type(dtype)
        match = DECIMAL_VALUE.fullmatch(token)
        if match:
            whole, fraction = match.groups()
            if len(whole.lstrip("0")) <= precision - scale and len(fraction or "") <= scale:
                return Decimal(token)
    raise ValueError(f"value does not fit {dtype}")


def csv_rows(spec, raw):
    try:
        content = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise InputError(f"{spec.relation}: invalid UTF-8") from error
    lines = io.StringIO(content, newline="").readlines()
    reader = csv.reader(lines, strict=True)
    rows = []
    previous_line = 0
    names = [name for name, _ in spec.columns]
    try:
        for record, cells in enumerate(reader, start=1):
            location = f"{spec.relation} record {record}, physical line {previous_line + 1}"
            raw_record = "".join(lines[previous_line:reader.line_num])
            previous_line = reader.line_num
            if not RECORD.fullmatch(raw_record) or "\x00" in raw_record:
                raise InputError(f"{location}: invalid quoting or NUL byte")
            if record == 1:
                if cells != names:
                    raise InputError(f"{location}: header mismatch, expected {names!r}, found {cells!r}")
                continue
            if len(cells) != len(names):
                raise InputError(f"{location}: expected {len(names)} fields, found {len(cells)}")
            values = []
            for token, (name, dtype) in zip(cells, spec.columns, strict=True):
                try:
                    values.append(convert(token, dtype, spec.null_marker))
                except ValueError as error:
                    raise InputError(f"{location}, column {name}: invalid {dtype}") from error
            rows.append(tuple(values))
    except csv.Error as error:
        raise InputError(f"{spec.relation}: CSV syntax near physical line {reader.line_num}: {error}") from error
    if not previous_line:
        raise InputError(f"{spec.relation}: missing header")
    return rows


def parquet_rows(db, spec, raw):
    path = str(spec.path.resolve())
    if any(character in path for character in "*?[]"):
        raise InputError(f"{spec.relation}: Parquet requires a literal path without glob characters")
    relation = db.read_parquet(path)
    columns = tuple(zip(relation.columns, map(str, relation.types), strict=True))
    if columns != spec.columns:
        raise InputError(f"{spec.relation}: Parquet schema mismatch, found {columns!r}")
    rows = relation.fetchall()
    if spec.path.read_bytes() != raw:
        raise InputError(f"{spec.relation}: source changed during import")
    return rows


def import_relation(db, spec):
    started = perf_counter()
    suffix = spec.path.suffix.lower()
    if suffix not in {".csv", ".parquet"}:
        raise InputError(f"{spec.relation}: unsupported file extension")
    try:
        raw = spec.path.read_bytes()
        rows = csv_rows(spec, raw) if suffix == ".csv" else parquet_rows(db, spec, raw)
        column_sql = ", ".join(f"{identifier(name)} {dtype}" for name, dtype in spec.columns)
        table = identifier(spec.relation)
        db.execute(f"CREATE TABLE {table} ({column_sql})")
        if rows:
            parameters = ", ".join("?" for _ in spec.columns)
            db.executemany(f"INSERT INTO {table} VALUES ({parameters})", rows)
    except (OSError, duckdb.Error) as error:
        raise InputError(f"{spec.relation}: {suffix} read or load failed: {type(error).__name__}") from error

    key = None
    if spec.key is not None:
        index = [name for name, _ in spec.columns].index(spec.key)
        frequency = Counter(row[index] for row in rows)
        key = {
            "column": spec.key, "nulls": frequency.pop(None, 0),
            "repeated": {value: count for value, count in frequency.items() if count > 1},
        }
    return {
        "relation": spec.relation, "format": suffix[1:], "sha256": sha256(raw).hexdigest(),
        "file_bytes": len(raw),
        "decoded_rows_json_bytes": len(json.dumps(rows, ensure_ascii=False, default=str).encode("utf-8")),
        "schema": spec.columns, "rows": len(rows), "rejected_rows": 0,
        "duplicate_rows": len(rows) - len(set(rows)), "key": key,
        "declared_snapshot": spec.snapshot, "declared_coverage": spec.coverage,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
    }


@contextmanager
def load_snapshot(extracts, required_relations):
    """Yield a typed snapshot and coverage report only after every file validates."""
    extracts = tuple(extracts)
    limitations = validate_manifest(extracts, tuple(required_relations))
    with duckdb.connect(":memory:") as db:
        files = [import_relation(db, spec) for spec in extracts]
        db.execute("BEGIN TRANSACTION READ ONLY")
        yield db, {"files": files, "limitations": limitations, "completeness_verified": False}
