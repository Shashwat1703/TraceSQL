"""Presentation metadata over versioned reports, without interpreting message text."""

from dataclasses import dataclass

VERSIONS = {"1.0": "static", "1.1": "native", "1.2": "native", "1.3": "generalized"}

STATES = {
    "empty": ("Empty", "neutral", "○"),
    "loading": ("Loading", "neutral", "◌"),
    "queued": ("Queued", "neutral", "◷"),
    "completed": ("Completed", "positive", "✓"),
    "incomplete": ("Incomplete", "caution", "◐"),
    "unsupported": ("Unsupported", "caution", "◇"),
    "rejected": ("Rejected", "negative", "×"),
    "failed": ("Failed", "negative", "×"),
    "resource_limit": ("Resource limit exceeded", "negative", "!"),
    "timeout": ("Timeout", "negative", "◷"),
    "server_busy": ("Server busy", "caution", "◷"),
    "stale": ("Stale results", "caution", "◐"),
    "unavailable": ("Unavailable", "neutral", "◇"),
}

EVIDENCE = {
    "structural_fact": ("Structural fact", "info", "◇"),
    "conditional_risk": ("Conditional risk", "caution", "△"),
    "schema_dependent": ("Schema-dependent evidence", "caution", "◇"),
    "data_dependent": ("Data-dependent interpretation", "caution", "◇"),
    "data_observation": ("Data-backed observation", "positive", "✓"),
    "business_dependent": ("Business-dependent interpretation", "caution", "◇"),
    "partial": ("Partial coverage", "caution", "◐"),
    "partial_population": ("Partial input population", "caution", "◐"),
    "unavailable_attribution": ("Attribution unavailable", "neutral", "◇"),
    "limited_attribution": ("Key-bucket attribution", "caution", "◐"),
    "verification_failed": ("Verification failed", "negative", "×"),
}

REPORT_STATUSES = {"completed", "incomplete", "unsupported", "rejected", "failed"}
STATIC_LIMITS = {
    "input_byte_limit", "statement_limit", "token_limit", "nesting_limit",
    "ast_node_limit", "ast_depth_limit", "scope_limit", "dependency_limit",
    "finding_limit", "report_byte_limit",
}
VERIFICATION_FAILURES = {
    "baseline_mismatch", "verification_failed", "native_reconciliation_failed",
    "snapshot_provenance_mismatch",
}


def label(code):
    return str(code).replace("_", " ").capitalize()


def state(code):
    return STATES.get(code) or EVIDENCE.get(code) or (label(code), "neutral", "◇")


@dataclass(frozen=True)
class ReportView:
    raw: dict
    scopes: tuple
    dependencies: tuple
    checkpoints: tuple
    gaps: tuple
    signals: tuple
    provenance: dict
    sql_excerpt: str | None


def adapt_report(report):
    version = report["schema_version"]
    mode = report["mode"]
    if VERSIONS.get(version) != mode or report["status"] not in REPORT_STATUSES:
        raise ValueError("Unsupported TraceSQL report contract")

    statements = report.get("statements", ())
    scopes = tuple(scope for stmt in statements for scope in stmt["scopes"])
    dependencies = tuple(edge for stmt in statements for edge in stmt["dependencies"])
    gaps = tuple(report.get("gaps", ())) + tuple(
        gap for item in (*statements, *scopes) for gap in item.get("gaps", ())
    )
    codes = {gap["code"] for gap in gaps}
    coverage = report["coverage"]
    native = report.get("native") or {}
    snapshot = native.get("snapshot") if mode == "native" else report.get("snapshot")
    provenance = {"Report": report["provenance"], "Parser": report["parser"]}
    for name, value in (
        ("Execution engine", report.get("execution_engine")),
        ("Snapshot", snapshot), ("Snapshot digest", report.get("snapshot_sha256")),
        ("Ingestion", report.get("ingestion")),
        ("Ingestion outcome", report.get("ingestion_outcome")),
        ("Comparator", (native.get("reconciliation") or {}).get("comparator")),
    ):
        if value is not None:
            provenance[name] = value

    signals = []
    if "partial" in coverage.values():
        signals.append("partial")
    limit_reached = codes & STATIC_LIMITS if mode == "static" else (
        "engine_memory_limit" in codes or any(code.startswith("budget_") for code in codes)
    )
    if report["status"] == "rejected" and limit_reached:
        signals.append("resource_limit")
    if snapshot and snapshot.get("completeness") == "partial":
        signals.append("partial_population")
    if coverage.get("attribution") == "unsupported" or any(
        item["attribution"] == "unavailable" for item in report.get("checkpoints", ())
    ):
        signals.append("unavailable_attribution")
    if coverage.get("attribution") == "partial" or native.get("attribution") == "key_buckets_only":
        signals.append("limited_attribution")
    if codes & VERIFICATION_FAILURES or report.get("baseline_verification") == "failed":
        signals.append("verification_failed")

    checkpoints = ()
    if mode == "native":
        checkpoints = tuple({
            "id": item["id"], "rows": item["population"]["rows"],
            "null_keys": item["population"]["null_key_rows"], "attribution": native["attribution"],
        } for item in native.get("checkpoints", ()))
    if mode == "generalized":
        scopes = tuple(report["scopes"])
        checkpoints = tuple({
            "id": item["id"], "rows": item["rows"], "attribution": item["attribution"],
            "null_keys": item["business_key"]["null_rows"] if item["business_key"] else None,
        } for item in report["checkpoints"])
    if checkpoints:
        signals.append("data_observation")

    fragments = [stmt["fragment"]["sql"] for stmt in statements if stmt.get("fragment")]
    excerpt = "\n\n".join(fragments) or native.get("original_sql")
    return ReportView(report, scopes, dependencies, checkpoints, gaps, tuple(signals), provenance, excerpt)
