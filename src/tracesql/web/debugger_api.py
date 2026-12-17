"""Bounded, same-origin adapter for the Data Debugger workbench."""

from base64 import b64decode
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlglot import exp
from sqlglot.errors import OptimizeError
from sqlglot.optimizer.scope import Scope, traverse_scope
from starlette.concurrency import run_in_threadpool

from ..csv_ingest import (
    COMPLETENESS, CsvIssue, CsvLimits, CsvRead, CsvSource, InputIssue, check_bytes, convert, ingest_csv,
)
from ..csv_records import CsvRecordError, csv_records
from ..diagnose_cli import fields, items, manifest_reference, string
from ..native_report import Column
from ..native_snapshot import Rejected, identifier, type_spec
from ..native_sql import Unparsed, Unsupported, plan_sql
from ..planner_grain import Grain, check_reference_schema
from ..planner_limits import BudgetExceeded, PlannerLimits
from ..planner_sql import BusinessKey, bind, identifier_key, parse
from ..syntax import Malformed, native_gap
from .static_api import error, local_json

CSV_LIMITS = CsvLimits()
PLANNER_LIMITS = PlannerLimits()
PROFILE_VERSIONS = {"native": "1.1", "csv-native": "1.2", "generalized": "1.3"}
# Base64 expansion, per-file padding, and a fixed allowance for SQL, schema and reference data.
UPLOAD_BODY_LIMIT = 4 * ((CSV_LIMITS.max_dataset_bytes + 2) // 3 + CSV_LIMITS.max_relations) + 512 * 1024
SOURCE_BODY_LIMIT = 6 * PLANNER_LIMITS.sql_chars + 1024
REFERENCE_LIMIT = 131_072
NO_STORE = {"Cache-Control": "no-store"}


def response(data):
    return JSONResponse(data, headers=NO_STORE)


def issue(code, message, **extra):
    return {"code": code, "detail": message, **extra}


def text(value, limit, label):
    value = string(value)
    if len(value) > limit or "\x00" in value:
        raise ValueError(f"Use at most {limit} characters and no NUL in {label}.")
    value.encode("utf-8")
    return value


def decode_files(entries):
    entries = items(entries)
    if len(entries) > CSV_LIMITS.max_relations:
        raise InputIssue(CsvIssue("relation_limit", f"Choose at most {CSV_LIMITS.max_relations} CSV files."))
    previous = 0
    result = []
    for index, entry in enumerate(entries):
        fields(entry, ("name", "data"))
        name = text(entry["name"], 255, "the filename")
        data = string(entry["data"])
        if not name.lower().endswith(".csv") or "/" in name or "\\" in name:
            raise InputIssue(CsvIssue("invalid_filename", f"File {index + 1} must have a .csv filename."))
        if len(data) > 4 * ((CSV_LIMITS.max_file_bytes + 2) // 3):
            check_bytes(CSV_LIMITS.max_file_bytes + 1, previous, CSV_LIMITS, name)
        try:
            raw = b64decode(data, validate=True)
        except ValueError as exception:
            raise ValueError("Upload CSV bytes as valid base64.") from exception
        check_bytes(len(raw), previous, CSV_LIMITS, name)
        previous += len(raw)
        result.append((name, raw))
    return result


def inspect_uploads(payload):
    fields(payload, ("files",))
    previews = []
    total_rows = 0
    for name, raw in decode_files(payload["files"]):
        preview = {"name": name, "size": len(raw), "headers": [], "preview": [], "rows": 0, "issue": None}
        previews.append(preview)
        reader = CsvRead()
        records = csv_records(reader.chunks(BytesIO(raw), 0, CSV_LIMITS, name),
                              CSV_LIMITS.max_columns, CSV_LIMITS.max_field_chars)
        try:
            headers = next(records, ())
            preview["headers"] = headers
            if not headers or any(not name for name in headers):
                raise CsvRecordError("missing_header", "Use a nonempty name for each column in the header.", 1)
            if len(set(map(str.lower, headers))) != len(headers):
                raise CsvRecordError("duplicate_header", "Use distinct column names.", 1)
            for number, row in enumerate(records, 2):
                total_rows += 1
                if total_rows > CSV_LIMITS.max_rows:
                    raise CsvRecordError("row_limit", f"Use at most {CSV_LIMITS.max_rows:,} rows in total.", number)
                if len(row) != len(headers):
                    raise CsvRecordError("row_width", f"Expected {len(headers)} fields and found {len(row)}.", number)
                preview["rows"] += 1
                if number <= 6:
                    preview["preview"].append([cell if len(cell) <= 256 else cell[:256] + "…" for cell in row])
        except CsvRecordError as exception:
            preview["issue"] = issue(exception.code, str(exception), record=exception.record)
        except UnicodeDecodeError:
            preview["issue"] = issue("invalid_utf8", "Save the CSV as UTF-8, with or without a BOM.")
    return {"files": previews}


def outline(sql, profile):
    result = {"nodes": [], "edges": [], "relations": [], "gaps": [],
              "input_sha256": sha256(sql.encode("utf-8")).hexdigest()}
    if not sql.strip():
        return result | {"gaps": [issue("empty_sql", "Enter one DuckDB SELECT.")]}, None

    def fragment(identifier):
        if identifier is None:
            return None
        start, end = identifier.meta.get("start"), identifier.meta.get("end")
        if start is None or end is None:
            return None
        return {"start": start, "end": end + 1, "sql": sql[start:end + 1], "precision": "exact_token"}

    try:
        tree = parse(sql, PLANNER_LIMITS)
        scopes = traverse_scope(tree)
        ids = {id(scope): f"query:{index}" for index, scope in enumerate(scopes)}
        relations = {}
        for scope in scopes:
            parent = scope.expression.parent
            cte = parent if isinstance(parent, exp.CTE) else None
            root = scope.expression is tree
            label = "Output query" if root else cte.alias if cte else "Nested query"
            projection = next((node for expr in scope.expression.selects for node in expr.walk()
                               if isinstance(node, exp.Identifier) and "start" in node.meta), None)
            anchor = cte.args["alias"].this if cte else projection
            origin = ids[id(scope)]
            result["nodes"].append({"id": origin, "label": label, "type": "root" if root else "scope",
                                    "description": "Root query" if root else "CTE" if cte else "Nested scope",
                                    "fragment": fragment(anchor)})
            for alias, (node, source) in scope.selected_sources.items():
                if isinstance(source, Scope):
                    target = ids[id(source)]
                    relationship = "reads_scope"
                elif isinstance(source, exp.Table) and isinstance(source.this, exp.Identifier):
                    name = ".".join(part.name for part in source.parts)
                    relation_key = identifier_key(name) if profile == "generalized" else name
                    target = f"relation:{relation_key}"
                    relationship = "reads_relation"
                    if relation_key not in relations:
                        relations[relation_key] = name
                        result["nodes"].append({"id": target, "label": name, "type": "relation",
                                                "description": "Detected source", "fragment": fragment(node.this)})
                else:
                    continue
                result["edges"].append({"source_id": origin, "target_id": target, "kind": relationship, "alias": alias})
        result["relations"] = sorted(relations.values(), key=str.lower)
        return result, tree
    except (Malformed, Unparsed) as exception:
        legacy = "parse_failed" if profile == "generalized" else "unsupported_native_query"
        gap = asdict(native_gap(exception, legacy, sql))
    except BudgetExceeded as exception:
        gap = issue(f"budget_{exception.name}", str(exception))
    except (Unsupported, OptimizeError, RecursionError) as exception:
        gap = issue("unsupported_query", str(exception))
    return result | {"nodes": [], "edges": [], "gaps": [gap]}, None


def statement(payload):
    fields(payload, ("sql", "profile"))
    profile = string(payload["profile"])
    if profile not in PROFILE_VERSIONS:
        raise ValueError("Choose a diagnostic profile.")
    sql = text(payload["sql"], PLANNER_LIMITS.sql_chars, "SQL")
    return sql, profile


def native_comparator(reference, plan):
    from ..native_metrics import Comparator, ReferenceContribution, validate_comparator

    fields(reference, ("label", "source_id", "rows"))
    label = text(reference["label"], 1024, "the comparator label")
    source_id = text(reference["source_id"], 1024, "the comparator source")
    if plan.shape != "grouped_sum":
        raise Rejected("Contribution comparators require a grouped SUM.")
    groups, measure = plan.field_types[:-1], plan.field_types[-1]
    total_type = "DECIMAL(38," + measure.split(",")[1]

    def value(raw, kind):
        return None if raw is None else convert(string(raw), kind, type_spec(kind), None)

    rows = []
    for row in items(reference["rows"]):
        fields(row, ("key", "group", "value"))
        group = items(row["group"])
        if len(group) != len(groups):
            raise Rejected("Comparator group fields must match the query's group fields.")
        dimensions = tuple(value(cell, kind) for cell, kind in zip(group, groups, strict=True))
        rows.append(ReferenceContribution(value(row["key"], "VARCHAR"), dimensions, value(row["value"], total_type)))
    return validate_comparator(Comparator(label, source_id, tuple(rows)), plan)


def check_configuration(configuration, dataset, sql, profile, tree):
    fields(configuration, ("snapshot_id", "completeness", "sources"), ("business_key", "grain", "comparator"))
    relation_key = identifier_key if profile == "generalized" else str
    key = None
    if "business_key" in configuration:
        key_input = configuration["business_key"]
        fields(key_input, ("relation", "column"))
        key = BusinessKey(string(key_input["relation"]), string(key_input["column"]))
        if not any(relation_key(key.relation) == relation_key(rel.name) and any(
            relation_key(col.name) == relation_key(key.column) and col.logical_type == "VARCHAR"
            for col in rel.columns
        ) for rel in dataset.snapshot.relations):
            raise Rejected("Choose a VARCHAR business key from a mapped source.")

    if profile == "generalized":
        from ..generalized import validate_inputs
        from ..planner_queries import generate

        if "comparator" in configuration:
            raise Rejected("Use a grain reference for the Generalized profile.")
        grain = None
        if "grain" in configuration:
            entry = configuration["grain"]
            fields(entry, ("columns", "null_policy"), ("reference",))
            ref = manifest_reference(entry["reference"]) if "reference" in entry else None
            grain = Grain(tuple(map(string, items(entry["columns"]))), string(entry["null_policy"]), ref)
        validate_inputs(dataset.snapshot, key, grain, None, PLANNER_LIMITS)
        plan = bind(sql, tree, dataset.snapshot.relations, key, PLANNER_LIMITS)
        if grain is not None:
            output = plan.scopes[-1].columns
            if set(map(identifier_key, grain.columns)) - {identifier_key(col.name) for col in output}:
                raise Rejected("Use output column names from the final SELECT for the declared grain.")
            check_reference_schema(grain, output)
        generate(plan, PLANNER_LIMITS)
        return {"business_key": key, "grain": grain}

    if "grain" in configuration:
        raise Rejected("Use Generalized diagnostics to declare output grain.")
    if key is None:
        raise Rejected("Choose a source relation and VARCHAR business key on the left input.")
    schemas = {rel.name: {col.name: col.logical_type for col in rel.columns} for rel in dataset.snapshot.relations}
    plan = plan_sql(sql, key.column, schemas)
    if key.relation != plan.left_name:
        raise Rejected("Choose a VARCHAR business key from the left input.")
    reference = configuration.get("comparator")
    if reference is None and profile == "native":
        raise Rejected("Supply a contribution comparator for Native comparator diagnostics.")
    return {"business_key": key.column, "comparator": native_comparator(reference, plan) if reference is not None else None}


def investigate(payload, execute):
    fields(payload, ("sql", "profile", "files", "configuration"))
    sql, profile = statement({name: payload[name] for name in ("sql", "profile")})
    files = decode_files(payload["files"])
    configuration = payload["configuration"]
    fields(configuration, ("snapshot_id", "completeness", "sources"), ("business_key", "grain", "comparator"))
    snapshot_id = text(configuration["snapshot_id"], 128, "the snapshot label")
    completeness = string(configuration["completeness"])
    if completeness not in COMPLETENESS:
        raise ValueError("Choose Complete, Partial or Unknown population completeness.")
    for name in ("grain", "comparator"):
        if name in configuration and len(json.dumps(configuration[name], ensure_ascii=True)) > REFERENCE_LIMIT:
            raise ValueError("The grain or comparator configuration exceeds the reference budget.")
    entries = items(configuration["sources"])
    if len(entries) != len(files):
        raise ValueError("Supply a mapping and explicit types for each CSV.")
    discovery, tree = outline(sql, profile)
    if tree is None:
        return {"ready": False, "issues": discovery["gaps"], "outline": discovery}

    with TemporaryDirectory(prefix="tracesql-upload-") as temporary:
        sources = []
        for index, (entry, (_, raw)) in enumerate(zip(entries, files, strict=True)):
            fields(entry, ("relation", "null_marker", "columns"))
            relation = text(entry["relation"], 128, "the relation")
            identifier(relation)
            column_entries = items(entry["columns"])
            if len(column_entries) > CSV_LIMITS.max_columns:
                return {"ready": False, "issues": [issue("column_limit", "Supply at most 64 columns.", relation=relation)]}
            columns = []
            for col in column_entries:
                fields(col, ("name", "type"))
                columns.append(Column(text(col["name"], CSV_LIMITS.max_field_chars, "the column name"),
                                      text(col["type"], 32, "the column type")))
            path = Path(temporary) / f"{index}.csv"
            path.write_bytes(raw)
            sources.append(CsvSource(relation, path, tuple(columns),
                                     text(entry["null_marker"], CSV_LIMITS.max_field_chars, "the NULL marker")))

        relation_key = identifier_key if profile == "generalized" else str
        mapped = {relation_key(source.relation) for source in sources}
        detected = {relation_key(name) for name in discovery["relations"]}
        missing = [name for name in discovery["relations"] if relation_key(name) not in mapped]
        issues = [issue("missing_mapping", f"Map a CSV to {name}.", relation=name) for name in missing]
        issues.extend(issue("unused_mapping", f"{source.relation} is not a detected source.", relation=source.relation)
                      for source in sources if relation_key(source.relation) not in detected)
        dataset = ingest_csv(sources, snapshot_id=snapshot_id, population=snapshot_id, completeness=completeness)
        validation = asdict(dataset.validation)
        issues.extend(validation["issues"])
        if not issues and dataset.snapshot is not None:
            try:
                options = check_configuration(configuration, dataset, sql, profile, tree)
            except BudgetExceeded as exception:
                issues.append(issue(f"budget_{exception.name}", str(exception)))
            except (Rejected, Unsupported, ValueError) as exception:
                issues.append(issue("invalid_configuration", str(exception)))
        if not execute or issues or dataset.snapshot is None:
            return {"ready": not issues and dataset.snapshot is not None, "issues": issues, "ingestion": validation,
                    "outline": discovery}
        if profile == "native":
            from ..native import run_native
            return run_native(sql, dataset.snapshot, **options)
        if profile == "csv-native":
            from ..csv_native import run_csv_native
            return run_csv_native(sql, dataset, **options)
        from ..generalized import run_csv_generalized
        return run_csv_generalized(sql, dataset, **options)


async def handle(request, operation, budget):
    payload, failure = await local_json(request, budget)
    if failure is not None:
        return failure
    try:
        result = await run_in_threadpool(operation, payload)
    except InputIssue as exception:
        return error(413 if exception.issue.code.endswith("_limit") else 422,
                     exception.issue.code, exception.issue.detail)
    except (ValueError, RecursionError) as exception:
        return error(422, "invalid_configuration", str(exception))
    except OSError:
        return error(503, "upload_unavailable", "Local temporary storage is unavailable.")
    if isinstance(result, dict):
        return response(result)
    return Response(result.to_json(), media_type="application/json", headers=NO_STORE)


async def discover_request(request: Request):
    return await handle(request, lambda payload: outline(*statement(payload))[0], SOURCE_BODY_LIMIT)


async def inspect_request(request: Request):
    return await handle(request, inspect_uploads, UPLOAD_BODY_LIMIT)


async def validate_request(request: Request):
    return await handle(request, lambda payload: investigate(payload, False), UPLOAD_BODY_LIMIT)


async def run_request(request: Request):
    return await handle(request, lambda payload: investigate(payload, True), UPLOAD_BODY_LIMIT)
