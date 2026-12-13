"""Validate trusted local CSV files into a single typed, immutable snapshot."""

import codecs
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, fields, replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from typing import BinaryIO, Literal

from .csv_records import CsvRecordError, csv_records
from .native_report import Column, Value
from .native_snapshot import Rejected, Snapshot, TypedRelation, identifier, type_spec, validate_snapshot

Completeness = Literal["complete", "partial", "unknown"]
COMPLETENESS = {"complete", "partial", "unknown"}
DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DECIMAL_TEXT = re.compile(r"[+-]?([0-9]+)(?:\.([0-9]+))?")
CHUNK_BYTES = 64 * 1024
LIMITATIONS = (
    "Population completeness and snapshot labels are caller declarations.",
    "The exact NULL marker is reserved in each source, including in quoted fields.",
    "Accepted typed rows are materialized in memory. CSV limits do not bound SQL execution or output.",
)


@dataclass(frozen=True)
class CsvLimits:
    max_file_bytes: int = 8 * 1024 * 1024
    max_dataset_bytes: int = 16 * 1024 * 1024
    max_relations: int = 8
    max_rows: int = 50_000
    max_columns: int = 64
    max_field_chars: int = 16_384


@dataclass(frozen=True)
class CsvSource:
    relation: str
    path: Path | str
    columns: tuple[Column, ...]
    null_marker: str
    completeness: Completeness | None = None


@dataclass(frozen=True)
class CsvIssue:
    code: str
    detail: str
    relation: str | None = None
    record: int | None = None
    column: str | None = None


@dataclass(frozen=True)
class CsvFileProvenance:
    relation: str
    file_sha256: str
    file_bytes: int
    columns: tuple[Column, ...]
    rows: int
    null_marker: str
    completeness: Completeness


@dataclass(frozen=True)
class CsvValidation:
    outcome: Literal["accepted", "rejected", "failed"]
    snapshot_id: str
    population: str
    completeness: Completeness
    limits: CsvLimits
    typed_snapshot_sha256: str | None = None
    files: tuple[CsvFileProvenance, ...] = ()
    issues: tuple[CsvIssue, ...] = ()
    limitations: tuple[str, ...] = LIMITATIONS
    profile: str = "typed-csv-1"


@dataclass(frozen=True)
class CsvIngestion:
    snapshot: Snapshot | None
    validation: CsvValidation


class InputIssue(ValueError):
    def __init__(self, issue: CsvIssue, *, failed: bool = False):
        super().__init__(issue.detail)
        self.issue = issue
        self.failed = failed


def ingest_csv(
    sources: Sequence[CsvSource],
    *,
    snapshot_id: str,
    population: str,
    completeness: Completeness = "unknown",
    limits: CsvLimits = CsvLimits(),
) -> CsvIngestion:
    """Return validated input only when the entire dataset is accepted."""
    validation = CsvValidation("rejected", snapshot_id, population, completeness, limits)
    try:
        effective = check_manifest(sources, snapshot_id, population, completeness, limits)
        validation = replace(validation, completeness=effective)
        prepared = inspect_files(sources, limits)
        relations, files = [], []
        total_bytes = total_rows = 0
        for source, path, metadata in prepared:
            relation, file = load_relation(source, path, metadata, completeness, limits, total_bytes, total_rows)
            relations.append(relation)
            files.append(file)
            total_bytes += file.file_bytes
            total_rows += file.rows

        snapshot = Snapshot(snapshot_id, population, tuple(relations), effective)
        typed, provenance = validate_snapshot(snapshot)
        return CsvIngestion(
            replace(snapshot, relations=typed),
            replace(validation, outcome="accepted", typed_snapshot_sha256=provenance.sha256,
                    files=tuple(sorted(files, key=lambda item: item.relation))),
        )
    except InputIssue as error:
        return CsvIngestion(None, replace(validation, outcome="failed" if error.failed else "rejected",
                                          issues=(error.issue,)))
    except Rejected as error:
        return CsvIngestion(None, replace(validation, issues=(CsvIssue("invalid_snapshot", str(error)),)))


def check_manifest(sources, snapshot_id, population, completeness, limits) -> Completeness:
    for item in fields(limits):
        value = getattr(limits, item.name)
        if type(value) is not int or value < 1:
            raise InputIssue(CsvIssue("invalid_limit", f"Set {item.name} to a positive integer."))
    if not snapshot_id.strip() or not population.strip() or not sources:
        raise InputIssue(CsvIssue("invalid_manifest", "Declare a snapshot label, population and at least one source."))
    if completeness not in COMPLETENESS:
        raise InputIssue(CsvIssue("invalid_completeness", "Declare complete, partial or unknown completeness."))
    if len(sources) > limits.max_relations:
        raise InputIssue(CsvIssue("relation_limit", f"Supply at most {limits.max_relations} source relations."))
    seen = set()
    effective = completeness
    for source in sources:
        name = source.relation
        try:
            identifier(name)
        except Rejected as error:
            raise InputIssue(CsvIssue("invalid_relation", str(error))) from error
        if name.lower() in seen:
            raise InputIssue(CsvIssue("duplicate_relation", "Use a distinct relation name.", name))
        seen.add(name.lower())
        if not source.columns:
            raise InputIssue(CsvIssue("missing_schema", "Declare at least one column.", name))
        if len(source.columns) > limits.max_columns:
            raise InputIssue(CsvIssue("column_limit", f"Declare at most {limits.max_columns} columns.", name))
        if source.completeness is not None and source.completeness not in COMPLETENESS:
            raise InputIssue(CsvIssue("invalid_completeness", "Declare complete, partial or unknown.", name))
        if completeness == "complete" and source.completeness in {"partial", "unknown"}:
            raise InputIssue(CsvIssue(
                "conflicting_completeness", "A complete dataset cannot contain a partial or unknown source.", name,
            ))
        if source.completeness == "partial":
            effective = "partial"
        if (not isinstance(source.null_marker, str) or not source.null_marker or "\x00" in source.null_marker
                or len(source.null_marker) > limits.max_field_chars):
            raise InputIssue(CsvIssue(
                "invalid_null_marker", "Declare a nonempty NULL marker within the field limit and without NUL.", name,
            ))
        columns = set()
        for column in source.columns:
            try:
                identifier(column.name)
                type_spec(column.logical_type)
            except Rejected as error:
                raise InputIssue(CsvIssue("invalid_column_schema", str(error), name, column=column.name)) from error
            if column.name.lower() in columns:
                raise InputIssue(CsvIssue("duplicate_column", "Use distinct column names.", name, column=column.name))
            columns.add(column.name.lower())
    return effective


def inspect_files(sources: Sequence[CsvSource], limits: CsvLimits):
    prepared = []
    seen = set()
    total = 0
    for source in sources:
        relation = source.relation
        try:
            path = Path(source.path).resolve(strict=True)
            metadata = path.stat()
        except (OSError, RuntimeError, ValueError) as error:
            raise InputIssue(CsvIssue("file_read_error", "Provide a readable local CSV file.", relation),
                             failed=True) from error
        if not stat.S_ISREG(metadata.st_mode):
            raise InputIssue(CsvIssue("invalid_file", "Supply a regular local file.", relation))
        if path in seen:
            raise InputIssue(CsvIssue("duplicate_file", "Map each CSV file to one relation.", relation))
        seen.add(path)
        check_bytes(metadata.st_size, total, limits, relation)
        total += metadata.st_size
        prepared.append((source, path, metadata))
    return prepared


def check_bytes(size: int, previous: int, limits: CsvLimits, relation: str) -> None:
    if size > limits.max_file_bytes:
        raise InputIssue(CsvIssue(
            "file_size_limit", f"Use at most {limits.max_file_bytes} bytes per file.", relation,
        ))
    if previous + size > limits.max_dataset_bytes:
        raise InputIssue(CsvIssue(
            "dataset_size_limit", f"Use at most {limits.max_dataset_bytes} bytes across all files.", relation,
        ))


def file_stamp(metadata: os.stat_result) -> tuple[int, int, int, int]:
    return metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns


class CsvRead:
    """Hash the same bounded byte stream that feeds the decoder."""

    def __init__(self):
        self.digest = sha256()
        self.size = 0

    def chunks(self, stream: BinaryIO, previous: int, limits: CsvLimits, relation: str) -> Iterator[str]:
        decoder = codecs.getincrementaldecoder("utf-8")()
        at_start = True
        allowance = min(limits.max_file_bytes, limits.max_dataset_bytes - previous)
        while chunk := stream.read(min(CHUNK_BYTES, allowance - self.size + 1)):
            self.size += len(chunk)
            check_bytes(self.size, previous, limits, relation)
            self.digest.update(chunk)
            text = decoder.decode(chunk)
            if at_start and text:
                text = text.removeprefix("\ufeff")
                at_start = False
            yield text
        yield decoder.decode(b"", final=True)


def load_relation(source, path, metadata, completeness, limits, total_bytes, total_rows):
    stream_state = CsvRead()
    try:
        with path.open("rb", buffering=0) as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or file_stamp(opened) != file_stamp(metadata):
                raise InputIssue(CsvIssue("file_changed", "The file changed before ingestion. Retry with a stable file.",
                                          source.relation), failed=True)
            records = csv_records(stream_state.chunks(stream, total_bytes, limits, source.relation),
                                  limits.max_columns, limits.max_field_chars)
            rows = parse_relation(records, source, limits, total_rows)
            if stream_state.size != opened.st_size or file_stamp(os.fstat(stream.fileno())) != file_stamp(opened):
                raise InputIssue(CsvIssue("file_changed", "The file changed during ingestion. Retry with a stable file.",
                                          source.relation), failed=True)
    except CsvRecordError as error:
        raise InputIssue(CsvIssue(error.code, str(error), source.relation, error.record)) from error
    except UnicodeDecodeError as error:
        raise InputIssue(CsvIssue("invalid_utf8", "Save the file as UTF-8, with or without a BOM.",
                                  source.relation)) from error
    except OSError as error:
        raise InputIssue(CsvIssue("file_read_error", "Provide a readable local CSV file.", source.relation),
                         failed=True) from error

    columns = tuple(source.columns)
    return (
        TypedRelation(source.relation, columns, tuple(rows)),
        CsvFileProvenance(source.relation, stream_state.digest.hexdigest(), stream_state.size, columns,
                          len(rows), source.null_marker, source.completeness or completeness),
    )


def parse_relation(records, source: CsvSource, limits: CsvLimits, prior_rows: int):
    header = next(records, None)
    if header is None:
        raise InputIssue(CsvIssue("missing_header", "Provide a column header as the first record.", source.relation, 1))
    expected = tuple(column.name for column in source.columns)
    if len(header) != len({name.lower() for name in header}):
        raise InputIssue(CsvIssue("duplicate_header", "Use distinct column names in the header.", source.relation, 1))
    if header != expected:
        raise InputIssue(CsvIssue("header_mismatch", "Match declared column names and order exactly.",
                                  source.relation, 1))
    columns = tuple((col, type_spec(col.logical_type)) for col in source.columns)
    rows = []
    for record, cells in enumerate(records, start=2):
        if prior_rows + len(rows) >= limits.max_rows:
            raise InputIssue(CsvIssue("row_limit", f"Use at most {limits.max_rows} data rows across all files.",
                                      source.relation, record))
        if len(cells) != len(columns):
            raise InputIssue(CsvIssue(
                "row_width", f"Expected {len(columns)} fields and found {len(cells)}.", source.relation, record,
            ))
        values = []
        for cell, (column, spec) in zip(cells, columns, strict=True):
            try:
                values.append(convert(cell, column.logical_type, spec, source.null_marker))
            except ValueError as error:
                raise InputIssue(CsvIssue("invalid_value", str(error), source.relation, record,
                                          column.name)) from error
        rows.append(tuple(values))
    return rows


def convert(cell: str, kind: str, spec: tuple[int, int] | None, marker: str) -> Value:
    if cell == marker:
        return None
    if kind == "VARCHAR":
        return cell
    if kind == "DATE":
        if DATE_TEXT.fullmatch(cell):
            try:
                return date.fromisoformat(cell)
            except ValueError:
                pass
        raise ValueError("Use a valid calendar date in YYYY-MM-DD format or the declared NULL marker.")

    precision, scale = spec
    match = DECIMAL_TEXT.fullmatch(cell)
    if match:
        whole, fraction = match.groups()
        if len(whole.lstrip("0")) <= precision - scale and len(fraction or "") <= scale:
            return Decimal(cell)
    raise ValueError(f"Use an exact {kind} without exponents or excess fractional digits, or the NULL marker.")
