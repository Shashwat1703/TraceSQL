"""Map a trusted local JSON manifest into the generalized CSV interface."""

from dataclasses import replace
import json
from pathlib import Path

from .csv_ingest import CsvSource, convert, ingest_csv
from .generalized import BusinessKey, Grain, GrainReference, PlannerLimits, make_report, run_csv_generalized
from .native_report import Column
from .native_snapshot import type_spec
from .planner_limits import CEILINGS
from .report import Gap, Status

MANIFEST_BYTES = 131_072


def read_text(path, maximum):
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("input file too large")
    return data.decode("utf-8-sig")


def fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() or obj.keys() - (set(required) | set(optional)):
        raise ValueError("unknown or missing manifest fields")


def string(value):
    if not isinstance(value, str):
        raise ValueError("a string field was expected")
    return value


def items(value):
    if not isinstance(value, list):
        raise ValueError("an array field was expected")
    return value


def manifest_reference(entry):
    fields(entry, ("source_id", "population", "types", "rows"))
    types = tuple(string(item) for item in items(entry["types"]))
    specs = tuple(type_spec(kind) for kind in types)
    rows = []
    for row in items(entry["rows"]):
        rows.append(tuple(
            None if value is None else convert(string(value), kind, spec, None)
            for value, kind, spec in zip(items(row), types, specs, strict=True)
        ))
    return GrainReference(string(entry["source_id"]), string(entry["population"]), tuple(rows), logical_types=types)


def parse_manifest(data, directory: Path):
    fields(data, ("snapshot_id", "population", "sources"), ("completeness", "business_key", "grain", "checkpoints",
                                                            "limits"))
    sources = []
    for entry in items(data["sources"]):
        fields(entry, ("relation", "path", "columns", "null_marker"), ("completeness",))
        columns = []
        for col in items(entry["columns"]):
            fields(col, ("name", "type"))
            columns.append(Column(string(col["name"]), string(col["type"])))
        sources.append(CsvSource(string(entry["relation"]), directory / string(entry["path"]), tuple(columns),
                                 string(entry["null_marker"]), entry.get("completeness")))
    key = None
    if "business_key" in data:
        fields(data["business_key"], ("relation", "column"))
        key = BusinessKey(string(data["business_key"]["relation"]), string(data["business_key"]["column"]))
    grain = None
    if "grain" in data:
        entry = data["grain"]
        fields(entry, ("columns",), ("null_policy", "reference"))
        reference = manifest_reference(entry["reference"]) if "reference" in entry else None
        grain = Grain(tuple(map(string, items(entry["columns"]))), string(entry.get("null_policy", "reject")), reference)
    selections = None
    if "checkpoints" in data:
        selections = tuple(map(string, items(data["checkpoints"])))
    limits = PlannerLimits(**data.get("limits", {}))
    dataset = ingest_csv(tuple(sources), snapshot_id=string(data["snapshot_id"]), population=string(data["population"]),
                         completeness=string(data.get("completeness", "unknown")))
    return dataset, key, grain, selections, limits


def diagnose(file: Path, manifest: Path):
    try:
        # Keep a UTF-8 BOM in the original SQL text if the caller supplied one.
        with file.open("rb") as stream:
            content = stream.read(4 * CEILINGS.sql_chars + 1)
        if len(content) > 4 * CEILINGS.sql_chars:
            raise ValueError("SQL file too large")
        sql = content.decode("utf-8")
        data = json.loads(read_text(manifest, MANIFEST_BYTES))
        dataset, key, grain, selection, limits = parse_manifest(data, manifest.parent)
    except OSError:
        return replace(make_report(), status=Status.FAILED,
                       gaps=(Gap("input_read_failed", detail="Could not read the SQL file or manifest."),))
    except (ValueError, TypeError, RecursionError):
        return replace(make_report(), status=Status.REJECTED,
                       gaps=(Gap("invalid_manifest", detail="Provide bounded UTF-8 SQL and a valid JSON CSV manifest."),))
    return run_csv_generalized(sql, dataset, business_key=key, grain=grain, checkpoints=selection, limits=limits)
