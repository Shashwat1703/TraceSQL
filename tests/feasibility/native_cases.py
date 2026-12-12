"""Synthetic input snapshots, native queries and declared comparators for T009-B."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb


FIXTURES = Path(__file__).parent / "fixtures" / "native"
SALES = """CREATE TABLE transactions (
    tx_id VARCHAR, tx_date DATE, product VARCHAR, customer_id VARCHAR, amount DECIMAL(12,2)
);
INSERT INTO transactions VALUES
    ('T001', '2026-11-05', 'P001', 'C001', 10000),
    ('T002', '2026-11-12', 'P001', 'C002', 20000),
    ('T003', '2026-11-20', 'P001', 'C003', 5000);
CREATE TABLE mappings (customer_id VARCHAR, territory VARCHAR);
INSERT INTO mappings VALUES ('C001', 'North'), ('C001', 'North'), ('C003', 'North');"""

SCAN_ROWS = """('S1', 'A', 'OK', 7), ('S2', 'A', 'BAD', 5),
    ('S3', 'B', NULL, 11), ('S4', 'A', 'OK', 3);"""
SCANS = """CREATE TABLE scans (
    scan_id VARCHAR, zone VARCHAR, status VARCHAR, units DECIMAL(12,2)
);
INSERT INTO scans VALUES """ + SCAN_ROWS
INTAKE = """CREATE TABLE intake (
    event_id VARCHAR, bay VARCHAR, flag VARCHAR, quantity DECIMAL(12,2)
);
INSERT INTO intake VALUES """ + SCAN_ROWS
LEFT = """CREATE TABLE bookings (booking_id VARCHAR, lane VARCHAR, code VARCHAR);
INSERT INTO bookings VALUES ('K1','A','X'), ('K2','B','Y'), ('K3','C','Z'), ('K4','D',NULL);
CREATE TABLE fees (code VARCHAR, cost DECIMAL(12,2));
INSERT INTO fees VALUES ('X', NULL), ('Z', 0), (NULL, 12.25);"""

MONTH = date(2026, 11, 1)
NORTH = (MONTH, "P001", "North")
UNMAPPED = (MONTH, "P001", "UNMAPPED")
# A07 applies to these synthetic sales comparisons only.
SALES_POLICY = (
    ("T001", NORTH, Decimal("10000.00")),
    ("T002", UNMAPPED, Decimal("20000.00")),
    ("T003", NORTH, Decimal("5000.00")),
)


@dataclass(frozen=True)
class Case:
    setup: str
    query: str
    key: str
    comparator: str
    reference: tuple | None = None

    @property
    def sql(self):
        return (FIXTURES / self.query).read_text(encoding="utf-8")


def warehouse(setup=SCANS):
    return Case(setup, "warehouse.sql", "scan_id", "pre-filter population")


CASES = {
    "sales": Case(SALES, "sales.sql", "tx_id", "A07 fixture policy", SALES_POLICY),
    "extra_mapping": Case(
        SALES + "\nINSERT INTO mappings VALUES ('C003', 'North');",
        "sales.sql", "tx_id", "A07 fixture policy", SALES_POLICY,
    ),
    "warehouse": warehouse(),
    "renamed": Case(INTAKE, "renamed.sql", "event_id", "pre-filter population"),
    "changed": warehouse(SCANS + "\nUPDATE scans SET status = 'OK', units = 11.25 WHERE scan_id = 'S3';"),
    "duplicate": warehouse(SCANS + "\nINSERT INTO scans VALUES ('S1', 'A', 'OK', 7);"),
    "null_key": warehouse(SCANS + "\nINSERT INTO scans VALUES (NULL, 'C', 'OK', 1.25);"),
    "left": Case(LEFT, "left.sql", "booking_id", "pre-filter join output"),
    "left_filter": Case(LEFT, "left_filter.sql", "booking_id", "pre-filter join output"),
}


def snapshot(setup):
    connection = duckdb.connect(":memory:")
    connection.execute(setup)
    connection.execute("BEGIN TRANSACTION READ ONLY")
    return connection
