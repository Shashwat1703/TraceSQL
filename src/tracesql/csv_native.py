"""Attach CSV validation provenance to the shared native diagnostic report."""

from dataclasses import dataclass, replace

from .csv_ingest import CsvIngestion, CsvValidation
from .native import make_native_report, run_native
from .native_metrics import Comparator
from .native_report import NativeReport
from .report import Coverage, Gap, Status

CSV_NATIVE_SCHEMA_VERSION = "1.2"


@dataclass(frozen=True, kw_only=True)
class CsvNativeReport(NativeReport):
    ingestion: CsvValidation
    schema_version: str = CSV_NATIVE_SCHEMA_VERSION


def run_csv_native(
    sql: str, dataset: CsvIngestion, business_key: str, *, comparator: Comparator | None = None,
) -> CsvNativeReport:
    """Diagnose a validated CSV snapshot or return its ingestion failure without executing SQL."""
    validation = dataset.validation
    if dataset.snapshot is None or validation.outcome != "accepted":
        report = make_native_report(sql)
        status = Status.FAILED if validation.outcome == "failed" else Status.REJECTED
        gaps = tuple(Gap(issue.code, detail=issue.detail) for issue in validation.issues)
        report = replace(report, status=status, gaps=gaps)
        ingestion_coverage = Coverage.PARTIAL
    else:
        report = run_native(sql, dataset.snapshot, business_key, comparator=comparator)
        ingestion_coverage = Coverage.COMPLETE
        if report.native and report.native.snapshot.sha256 != validation.typed_snapshot_sha256:
            report = replace(report, status=Status.FAILED, native=None,
                             gaps=(Gap("snapshot_provenance_mismatch"),))
    return CsvNativeReport(**(vars(report) | {
        "schema_version": CSV_NATIVE_SCHEMA_VERSION,
        "coverage": report.coverage | {"ingestion": ingestion_coverage},
        "ingestion": validation,
    }))
