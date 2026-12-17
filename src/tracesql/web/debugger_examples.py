"""Registered synthetic examples and their stored debugger reports."""

from base64 import b64encode
from pathlib import Path

EXAMPLES = {
    "native": ("Invisible JOIN error", "Native comparator"),
    "csv-native": ("CSV sales reconciliation", "CSV-native"),
    "generalized": ("Sales by date and territory", "Generalized"),
    "enterprise": ("Enterprise CTE investigation", "Generalized"),
}
HERE = Path(__file__).resolve().parent
DIRECTORY = HERE / "debugger_fixtures"
if not DIRECTORY.is_dir():
    DIRECTORY = HERE.parents[2] / "examples/debugger"


def read_example(slug):
    if slug == "enterprise":
        return example_payload(
            "enterprise", "generalized", "synthetic-enterprise", (
                ("ledger", (("id", "VARCHAR"), ("quarter", "VARCHAR"), ("entity", "VARCHAR"),
                            ("product", "VARCHAR"), ("amount", "DECIMAL(12,2)"), ("state", "VARCHAR"))),
                ("product_map", (("sku", "VARCHAR"), ("flag", "VARCHAR"))),
                ("approvals", (("entity", "VARCHAR"), ("decision", "VARCHAR"))),
            ), {"relation": "ledger", "column": "id"},
            grain={"columns": ["quarter", "entity", "product"], "null_policy": "reject"},
        )
    sql_name = "generalized" if slug == "generalized" else "native"
    sources = (
        ("transactions", (("tx_id", "VARCHAR"), ("tx_date", "DATE"), ("product", "VARCHAR"),
                          ("customer_id", "VARCHAR"), ("amount", "DECIMAL(12,2)"))),
        ("mappings", (("customer_id", "VARCHAR"), ("territory", "VARCHAR"))),
    )
    key = {"relation": "transactions", "column": "tx_id"}
    if slug == "generalized":
        return example_payload(sql_name, slug, "synthetic-sales", sources, key,
                               grain={"columns": ["tx_date", "product", "territory"], "null_policy": "reject"})
    comparator = {
        "label": "Supplied synthetic reference",
        "source_id": "synthetic-sales-reference",
        "rows": [
            {"key": tx, "group": ["2026-11-01", "P001", "North"], "value": value}
            for tx, value in (("T001", "10000.00"), ("T002", "20000.00"), ("T003", "5000.00"))
        ],
    }
    return example_payload(sql_name, slug, "synthetic-sales", sources, key, comparator=comparator)


def example_payload(sql_name, profile, label, schemas, key, **reference):
    sources = [{"relation": relation, "null_marker": "__NULL__",
                "columns": [{"name": name, "type": kind} for name, kind in columns]}
               for relation, columns in schemas]
    configuration = {"snapshot_id": label, "completeness": "complete", "sources": sources,
                     "business_key": key, **reference}
    return {"profile": profile, "sql": (DIRECTORY / f"{sql_name}.sql").read_text(encoding="utf-8"),
            "files": [{"name": f"{source['relation']}.csv",
                       "data": b64encode((DIRECTORY / f"{source['relation']}.csv").read_bytes()).decode("ascii")}
                      for source in sources],
            "configuration": configuration}
