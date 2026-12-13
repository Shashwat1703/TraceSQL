"""Validate and materialize immutable typed inputs for one local native job."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256
import json
import re
from typing import Literal

from .native_report import Column, InputPopulation, SnapshotProvenance, Value
from .report import encode_value

DECIMAL = re.compile(r"DECIMAL\(([1-9][0-9]?),([0-9]|[1-9][0-9])\)")


class Rejected(ValueError):
    """The declared input or comparator cannot be represented exactly."""


@dataclass(frozen=True)
class TypedRelation:
    name: str
    columns: tuple[Column, ...]
    rows: tuple[tuple[Value, ...], ...]


@dataclass(frozen=True)
class Snapshot:
    id: str
    population: str
    relations: tuple[TypedRelation, ...]
    completeness: Literal["complete", "partial", "unknown"] = "unknown"


def canonical(value) -> str:
    return json.dumps(value, default=encode_value, ensure_ascii=True, separators=(",", ":"))


def fingerprint(header, rows) -> str:
    digest = sha256(canonical(header).encode("utf-8"))
    for row in sorted(canonical(row) for row in rows):
        digest.update(b"\n")
        digest.update(row.encode("utf-8"))
    return digest.hexdigest()


def type_spec(logical_type: str) -> tuple[int, int] | None:
    if logical_type in {"VARCHAR", "DATE"}:
        return None
    match = DECIMAL.fullmatch(logical_type)
    if match:
        precision, scale = map(int, match.groups())
        if scale <= precision <= 38:
            return precision, scale
    raise Rejected("Use VARCHAR, DATE or an exact DECIMAL(p,s) with p at most 38.")


def typed_value(value: Value, logical_type: str) -> Value:
    spec = type_spec(logical_type)
    if value is None:
        return None
    if logical_type == "VARCHAR" and type(value) is str:
        return value
    if logical_type == "DATE" and type(value) is date:
        return value
    if spec and type(value) is Decimal and value.is_finite():
        precision, scale = spec
        if value and value.adjusted() >= precision - scale:
            raise Rejected("A decimal value exceeds its declared precision.")
        with localcontext() as context:
            context.prec = 40
            scaled = value.quantize(Decimal((0, (1,), -scale)))
        if scaled == value:
            return scaled.copy_abs() if not scaled else scaled
    raise Rejected("A value cannot be represented exactly in its declared logical type.")


def identifier(name: str) -> str:
    if not isinstance(name, str) or not name or "\x00" in name:
        raise Rejected("Provide a nonempty SQL identifier without a NUL character.")
    return '"' + name.replace('"', '""') + '"'


def validate_snapshot(snapshot: Snapshot) -> tuple[tuple[TypedRelation, ...], SnapshotProvenance]:
    if not snapshot.id.strip() or not snapshot.population.strip() or not snapshot.relations:
        raise Rejected("Declare a snapshot ID, population and typed relations.")
    if snapshot.completeness not in {"complete", "partial", "unknown"}:
        raise Rejected("Declare population completeness as complete, partial or unknown.")
    typed = []
    tables = set()
    manifest = []
    for relation in snapshot.relations:
        identifier(relation.name)
        name = relation.name.lower()
        if name in tables or not relation.columns:
            raise Rejected("Use distinct named relations with explicit columns.")
        tables.add(name)
        seen = set()
        for column in relation.columns:
            identifier(column.name)
            if column.name.lower() in seen:
                raise Rejected("Declare distinct column names in each relation.")
            seen.add(column.name.lower())
            type_spec(column.logical_type)
        rows = []
        for row in relation.rows:
            if len(row) != len(relation.columns):
                raise Rejected("Each input row must match the declared column count.")
            rows.append(tuple(typed_value(value, col.logical_type) for value, col in zip(row, relation.columns)))
        typed.append(TypedRelation(relation.name, tuple(relation.columns), tuple(rows)))
        schema = [(col.name, col.logical_type) for col in relation.columns]
        manifest.append((relation.name, fingerprint(schema, rows)))
    typed.sort(key=lambda relation: relation.name)
    inputs = tuple(InputPopulation(relation.name, relation.columns, len(relation.rows)) for relation in typed)
    return tuple(typed), SnapshotProvenance(
        snapshot.id, snapshot.population, snapshot.completeness,
        fingerprint((snapshot.id, snapshot.population, snapshot.completeness), manifest), inputs,
    )


def materialize(connection, relations: tuple[TypedRelation, ...]) -> None:
    for relation in relations:
        table = identifier(relation.name)
        columns = ", ".join(f"{identifier(col.name)} {col.logical_type}" for col in relation.columns)
        connection.execute(f"CREATE TABLE {table} ({columns})")
        if relation.rows:
            markers = ", ".join("?" for _ in relation.columns)
            # Bind validated exact values as text. DuckDB's Python DATE binding uses
            # the extreme Python dates as infinity sentinels.
            parameters = (
                tuple(encode_value(value) if type(value) in {date, Decimal} else value for value in row)
                for row in relation.rows
            )
            connection.executemany(f"INSERT INTO {table} VALUES ({markers})", parameters)
