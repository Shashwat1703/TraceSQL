"""Command line adapters for the shared TraceSQL reports."""

import argparse
import sys
from pathlib import Path

from .report import Gap, Report, Status
from .static import analyze, make_report, reject
from .static_limits import INPUT_BYTES

EXIT_CODES = {
    Status.COMPLETED: 0,
    Status.INCOMPLETE: 3,
    Status.UNSUPPORTED: 3,
    Status.REJECTED: 2,
    Status.FAILED: 1,
}


def human(report: Report) -> str:
    lines = [
        f"{report.status} | {len(report.statements)} statement(s) | "
        f"{len(report.findings)} finding(s) | {len(report.source_relations)} source relation(s)"
    ]
    if report.status == Status.COMPLETED and not report.findings:
        lines.append("No findings in the supported checks.")
    for finding in report.findings:
        lines.append(
            f"{finding.scope_id} {finding.fragment.clause} {finding.rule_id} "
            f"[{finding.evidence}]: {finding.consequence}"
        )
    if report.status in {Status.INCOMPLETE, Status.UNSUPPORTED}:
        lines.append("Coverage limited. Use --json for statement and scope details.")
    for gap in report.gaps:
        lines.append(gap.detail or gap.code)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracesql", description="Review Databricks SQL statically.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    command = subcommands.add_parser("analyze", help="Analyze a UTF-8 SQL file")
    command.add_argument("file", type=Path)
    command.add_argument("--grain", action="append", metavar="OUTPUT_NAME",
                         help="Expected output grain dimension (repeat for a composite grain)")
    command.add_argument("--json", action="store_true", help="Emit the versioned JSON report")
    command = subcommands.add_parser("diagnose", help="Diagnose trusted local CSV data and emit JSON")
    command.add_argument("file", type=Path, help="DuckDB SQL file")
    command.add_argument("--manifest", type=Path, required=True, help="JSON file mapping CSV sources")
    args = parser.parse_args(argv)

    if args.command == "diagnose":
        try:
            from .diagnose_cli import diagnose
        except ModuleNotFoundError as error:
            if error.name != "duckdb":
                raise
            print("Install TraceSQL with the native extra to run diagnose.", file=sys.stderr)
            return 1
        report = diagnose(args.file, args.manifest)
        sys.stdout.buffer.write(report.to_json().encode("utf-8"))
        return EXIT_CODES[report.status]

    try:
        with args.file.open("rb") as stream:
            data = stream.read(INPUT_BYTES + 1)
        if len(data) > INPUT_BYTES:
            report = reject("input_byte_limit")
        else:
            sql = data.decode("utf-8")
            report = analyze(sql, expected_grain=args.grain) if args.grain else analyze(sql)
    except UnicodeDecodeError:
        report = make_report(
            Status.REJECTED, None, gaps=(Gap("invalid_encoding", detail="Provide a UTF-8 SQL file."),),
        )
    except OSError:
        report = make_report(
            Status.FAILED, None, gaps=(Gap("input_read_failed", detail="Could not read the SQL file."),),
        )
    except Exception as error:
        report = make_report(
            Status.FAILED, None,
            gaps=(Gap("analysis_failed", detail=f"Unexpected analysis error ({type(error).__name__})."),),
        )

    if args.json:
        sys.stdout.buffer.write(report.to_json().encode("utf-8"))
    else:
        print(human(report))
    return EXIT_CODES[report.status]


if __name__ == "__main__":
    raise SystemExit(main())
