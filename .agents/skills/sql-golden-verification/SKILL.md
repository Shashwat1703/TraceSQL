---
name: sql-golden-verification
description: Verify TraceSQL parser bindings, static findings or diagnostics with independently labelled SQL golden cases and paired valid lookalikes. Use when adding or checking SQL behavior and coverage in this repository.
---

# Verify TraceSQL SQL golden cases

1. Read the release capability matrix in `docs/planning/scope-priorities.md` and the applicable test instructions. Use synthetic SQL and preserve the T009 feasibility tests as the historical baseline.
2. Before inspecting output, label the expected source and scope links, clauses, rule IDs, evidence class and gaps. Derive any data-backed expectations from fixture rows by hand or a separately authorized reference. Name the population and keys and distinguish absent groups, NULLs and zeros.
3. Pair a positive with a nearby valid lookalike that changes the decisive SQL condition. For partial analysis, include an unresolved dependency and an independent supported scope or statement. Assert expected absences as well as expected findings so missed and overstated coverage both fail.
4. Run the focused tests with `python -m pytest -q tests/production` (optionally narrow with `-k`) in the project environment. Inspect the CLI JSON with `tracesql analyze <fixture.sql> --json` when delivery matters. For execution cases, verify the untouched baseline and sibling diagnostic results against the same declared population.
5. Record the actual command, exit status, material failures, corrections and rerun. Compare failures to the independent expectation before changing code or assertions. Run `python -m pytest -q tests/feasibility` before closing a change and record remaining coverage gaps.
