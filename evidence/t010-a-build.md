# T010-A · Production foundation and static vertical slice

Build began from clean `main` at the owner-approved Plan checkpoint `688c68697c3beb0bd95076a459ed49d06ed102ce`. The local `origin/main` tracking reference matched. The existing Python 3.13.17 virtual environment supplied pip 26.2.2 and the preserved feasibility pins. The task brief recommended GPT-6.2 Sol with Medium reasoning. Actual settings are unconfirmed.

## Delivered and verified boundaries

- `report.py` defines v1.0 with mode, parser and optional execution engine, provenance, overall status, capability coverage, statements, findings and graph links. A finding has a statement/scope/rule occurrence ID, clause and fragment precision, severity, confidence, evidence class, assumptions, limitations, consequence and manual verification guidance. IDs repeat for the same normalized script and profile. Editing statement or finding order can change IDs.
- `static.py` resolves nested Databricks query scopes with SQLGlot. `static_sql.py` recognizes flat statement boundaries and bounded placeholders. `static_rules.py` provides structural star findings and conditional LEFT JOIN null rejection and simple equijoin fan-out into a projected SUM. `cli.py` renders the same report. DuckDB and web libraries are outside the static import path. Native diagnostics, ingestion, worker and web adapters remain future work.
- Each scope has a parent ID. Directed edges start at the reading scope and point to a scope, candidate catalog relation or unresolved input. Edge aliases preserve multiple links to one target. Correlated column references identify the enclosing source scope and target. These identifiers let a frontend render the dependency graph from the report. A named catalog relation can be a view or a table.
- Scope gaps propagate to dependent checks. Independent scopes retain findings. Value parameters make input coverage partial even when the expression remains assessable. Unsupported sequential session context reduces later coverage. Catalog/schema validation, exact editor offsets, broader rules, execution and measured row impact remain deferred.
- Structured output uses deterministic ordering, UTF-8 and LF. The provenance hash uses text normalized for an optional initial BOM and newlines. Regenerated fragments identify the parsed expression and clause. Source statements and template excerpts reflect normalized input.

## Verification and failures

Commands use the existing Python environment. Fixtures were synthetic.

| Command or check | Observed outcome |
| --- | --- |
| `python -m pip install --only-binary=:all: setuptools==80.9.0` | The default sandbox could not resolve PyPI. A focused network escalation installed the pin. |
| `python -m pip install --no-build-isolation --no-deps -e .` | Editable wheel creation first failed under the long Windows app temp path. Command-local `TEMP` and `TMP` pointing to ignored scratch allowed the retry to install `tracesql-0.1.0`. |
| `python -m pytest -q tests/production` | First run reported 1 failure and 22 passes. The independent delimiter-only case expected rejection and exposed an `IndexError` on an empty statement list. The analyzer now rejects before aggregating. Review also found mixed-case template excerpts and opaque table functions needed explicit handling. The focused rerun passed 26 tests. |
| `python -m pytest -q tests/feasibility` | 120 passed in 13.54 s with exit 0. |
| `python -m pytest -q tests/feasibility tests/production` | Initial collection found a duplicate `test_static.py` basename. Renamed the production module and kept both suites' assertions. Combined rerun reported `146 passed in 15.89s` with exit 0. |
| `python -m pip check` | `No broken requirements found.` |
| `python -m pip wheel --no-build-isolation --no-deps --wheel-dir dist .` | Built `tracesql-0.1.0-py3-none-any.whl`. A `python -S` process using the wheel contents and only SQLGlot analyzed `SELECT 1`. Wheel metadata listed SQLGlot 30.40.0 as the sole runtime dependency. DuckDB, FastAPI and Jinja2 were unavailable in that process. |
| Console entry point and CI smoke | Windows application control blocked the generated `tracesql.exe`. Installed metadata resolved `tracesql` to `tracesql.cli:main` and the entry point function ran successfully. The workflow smoke step uses `python -m tracesql.cli` and passed when its PowerShell block ran locally. |
| Git whitespace | `git diff --check HEAD` and `git diff --no-index --check` on all 17 new files produced no whitespace errors. |

Golden cases cover ordinary and enterprise queries, template suppression, dependent and independent scopes, positive detections and valid lookalikes, parser recovery, status and exit codes, and byte-for-byte JSON equality across normalized inputs. Feasibility tests and evidence retain their original contents.

## CLI observations

```text
> python -m tracesql.cli analyze tests/production/fixtures/ordinary.sql
completed | 1 statement(s) | 0 finding(s) | 1 source relation(s)
No findings in the supported checks.
exit=0

> python -m tracesql.cli analyze tests/production/fixtures/incomplete.sql --json
exit=3
```

Selected JSON fields from the second command, projected for readability.

```json
{"schema_version":"1.0","status":"incomplete","source_relations":"partial","input_resolution":"partial","findings":["s2/root/select_star[1]"]}
```

The enterprise fixture returned two statements, nine catalog-unverified relations and three findings. These were the WHERE null-rejection risk in `inspected`, JOIN fan-out risk in `labelled_route_units` and SELECT-star fact in the independent statement. Coverage was incomplete and the CLI exited 3. A missing file returned `failed` and exited 1.

## Codex skill and CI

The skill-creator instructions were read before drafting the [SQL golden-case skill](../.agents/skills/sql-golden-verification/SKILL.md). Installed Codex CLI 0.177.3 and OpenAI's documented `.agents/skills/` project convention were checked. The new skill was explicitly read in this session before production golden tests were written. Its workflow was applied to the null-rejection and OR/IS NULL lookalike, incomplete and independent control, failure investigation and rerun. The bundled `quick_validate.py` printed `Skill is valid!` with PyYAML pinned in ignored scratch. A direct Codex `debug prompt-input` discovery probe returned Windows access denied. The recorded use is a manual load and application. Automatic runtime activation remains unverified. [OpenAI project skill convention](https://developers.openai.com/api/reference/cli)

The [workflow](../.github/workflows/ci.yml) uses Windows with Python 3.13.17, pinned actions and dependencies, read-only repository contents and checkout credential persistence disabled. It runs both suites and exercises clean and incomplete CLI outputs. Advisory findings can exit 0 and smoke controls expect incomplete cases to exit 3. Unexpected CLI exits and test failures fail the job. Local YAML parsing and trigger, permission and action-pin assertions passed. GitHub Actions has yet to run this workflow. [Windows Python manifest](https://github.com/actions/python-versions/blob/main/versions-manifest.json) · [Checkout pin](https://github.com/actions/checkout/commit/3d3c42e5aac5ba805825da76410c181273ba90b1) · [Setup Python pin](https://github.com/actions/setup-python/commit/5fda3b95a4ea91299a34e894583c3862153e4b97)

## Next Build task

Recommend T010-B for the bounded native baseline and checkpoint adapter, reusing the sales and warehouse references and typed input semantics. Establish independent equality of the untouched typed baseline, checkpoint multiplicities, and attributable key and group results. Use that result for the first thin web adapter. Evaluate the measure-independent projection/filter candidate under separate owner-approved verification. [Owner-directed Build priorities](../docs/planning/scope-priorities.md#owner-directed-build-priorities--t010-a)

## Owner review and approval

The owner reviewed and approved T010-A as the initial production vertical slice in the T010-B task brief. The owner authorized committing and pushing the T010-A checkpoint. Subsequent review candidates are broader enterprise template recognition, more precise rule applicability and coverage, rule-specific dependency checks, improved schema-aware binding, more meaningful severity and confidence classifications, bounded input handling, verification of automatic skill discovery, and changed-SQL advisory PR analysis.

The approved code was pushed as `63dd31eb14074b2df1b350a431cdbf62e52e13ea`. A follow-up limited to Windows checkout line endings for one CSV fixture passed remote CI at `4307701ad049909ee8e18664cda5fb1d600cef32`. [Push and CI evidence](t010-b-native.md#t010-a-checkpoint)
