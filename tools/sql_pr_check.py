"""Publish advisory static analysis for changed SQL blobs."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

# The workflow extracts this script and its imports from the base commit.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tracesql.report import Status
from tracesql.static import analyze, normalize_sql
from tracesql.static_limits import INPUT_BYTES


MAX_FILES = 20
MAX_DIFF_BYTES = 256 * 1024
MAX_DETAILS = 10


def git_bytes(*args, maximum):
    with subprocess.Popen(
        ("git", *args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as process:
        data = process.stdout.read(maximum + 1)
        if len(data) > maximum:
            process.kill()
            return None
        if process.wait(timeout=10):
            raise RuntimeError("Git could not read the requested diff or object")
        return data


def changed_sql(base, head):
    diff = git_bytes(
        "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff",
        base, head, "--", maximum=MAX_DIFF_BYTES,
    )
    if diff is None:
        return None
    fields = iter(diff.split(b"\0")[:-1])
    changes = []
    for metadata, raw_path in zip(fields, fields, strict=True):
        if raw_path.lower().endswith(b".sql"):
            _, mode, _, blob, change = metadata.decode("ascii").split()
            changes.append((raw_path.decode("utf-8", errors="backslashreplace"), mode, blob, change))
    return changes


def text(value):
    # Each detail occupies one line inside a Markdown code fence.
    return "".join(char if char.isprintable() and char != "`" else " " for char in value)[:500]


def print_details(sql, report):
    normalized = normalize_sql(sql)
    for finding in report.findings[:MAX_DETAILS]:
        location = f"{finding.statement_id}, {finding.fragment.clause or 'statement'}"
        if finding.navigation is not None:
            location = f"line {normalized.count(chr(10), 0, finding.navigation.start) + 1}, {location}"
        print(f"  {location}: {finding.rule_id} [{finding.severity}, {finding.evidence}]")
        print(f"    Impact: {text(finding.consequence)}")
        print(f"    Verify: {text(finding.verification)}")
    if len(report.findings) > MAX_DETAILS:
        print(f"  {len(report.findings) - MAX_DETAILS} additional finding(s) omitted.")
    gaps = list(report.gaps)
    for statement in report.statements:
        gaps.extend(statement.gaps)
        for scope in statement.scopes:
            gaps.extend(scope.gaps)
    unique = list(dict.fromkeys((gap.code, gap.detail) for gap in gaps))
    for code, detail in unique[:MAX_DETAILS]:
        print(f"  Coverage gap: {code}" + (f" — {text(detail)}" if detail else ""))
    if len(unique) > MAX_DETAILS:
        print(f"  {len(unique) - MAX_DETAILS} additional coverage gap(s) omitted.")
    for area, coverage in report.coverage.items():
        if coverage in {"partial", "unsupported", "not_assessed"}:
            print(f"  Coverage: {area} is {coverage}")


def review(base, head, require_complete, blocked_rules):
    print("## TraceSQL SQL PR check\n")
    print("Static analysis of whole changed SQL files. Catalog, data and runtime behavior are outside this check.")
    print("Findings are advisory unless the repository opts into a blocking policy.\n")
    print("```text")
    changes = changed_sql(base, head)
    incomplete = changes is None
    failed = False
    rule_hits = set()
    if changes is None:
        print(f"Coverage unavailable: Git change list exceeds {MAX_DIFF_BYTES} bytes.")
        changes = []
    elif not changes:
        print("No changed SQL files.")
    for path, mode, blob, change in changes[:MAX_FILES]:
        label = text(path)
        if change == "D":
            print(f"{label} — deleted (no SQL remains to analyze)")
            continue
        if mode not in {"100644", "100755"}:
            print(f"{label} — not assessed: Git entry is not a regular file.")
            incomplete = True
            continue
        payload = git_bytes("cat-file", "blob", blob, maximum=INPUT_BYTES)
        if payload is None:
            print(f"{label} — rejected: file exceeds {INPUT_BYTES} bytes.")
            incomplete = True
            continue
        try:
            sql = payload.decode("utf-8")
        except UnicodeDecodeError:
            print(f"{label} — rejected: file is not UTF-8.")
            incomplete = True
            continue
        report = analyze(sql)
        print(f"{label} — {report.status}, {len(report.findings)} finding(s)")
        incomplete |= report.status != Status.COMPLETED
        failed |= report.status == Status.FAILED
        rule_hits.update(finding.rule_id for finding in report.findings if finding.rule_id in blocked_rules)
        print_details(sql, report)
    if len(changes) > MAX_FILES:
        incomplete = True
        print(f"Coverage partial: {len(changes) - MAX_FILES} SQL file(s) omitted after the {MAX_FILES}-file limit.")
    print("```\n")
    if failed:
        print("Outcome: analyzer failure.")
        return 2
    if rule_hits or (incomplete and require_complete):
        if rule_hits:
            print("Blocking rules matched: " + ", ".join(sorted(rule_hits)))
        if incomplete and require_complete:
            print("The configured policy requires complete coverage.")
        return 1
    print("Outcome: advisory. Coverage limits are listed above." if incomplete else "Outcome: advisory.")
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args()
    require_complete = os.getenv("TRACESQL_PR_REQUIRE_COMPLETE", "").lower()
    blocked_rules = set(os.getenv("TRACESQL_PR_BLOCK_RULES", "").replace(",", " ").split())
    if require_complete not in {"", "true", "false"} or any(
        not (rule.isascii() and rule.replace("_", "").isalnum()) for rule in blocked_rules
    ):
        print("Outcome: invalid TraceSQL repository policy configuration.")
        return 2
    try:
        return review(args.base, args.head, require_complete == "true", blocked_rules)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        print("```\n\nOutcome: tool failure while reading the Git diff or SQL objects.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
