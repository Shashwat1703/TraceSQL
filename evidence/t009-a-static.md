# T009-A · Static SQL feasibility evidence

13 December 2026 · **Pass for experiment 1's bounded static profile.** The core and enterprise runs both passed after the corrections below. Expected partial coverage remained visible. Plan remains open. This is parser and static scope evidence for A01–A03, B01–B03, B08 and D02. Hosted use, CLI policy enforcement under A06/B09 and SQL execution remain future validation. [Protocol](../docs/planning/feasibility-experiments.md#1-static-parsing-and-dependency-discovery)

## Environment and commands

The owner-provided Python executable returned **3.13.17**. Creating `.venv` and importing both libraries inside it succeeded. Runtime package metadata declares Python >=3.9 for SQLGlot and >=3.10 for pytest. The observed versions were **SQLGlot 30.40.0** and **pytest 9.2.0**. The [requirements file](../tests/feasibility/requirements-static.txt) pins both and the five installed transitive dependencies. Git ignores the environment.

Commands below ran from the repository root. For compactness, commands beginning with `-m`, `-c` or `tests/feasibility/static_probe.py` used the exact PowerShell prefix `& .\.venv\Scripts\python.exe`. The initial Python invocation used the owner-provided absolute path, represented here by `$python313`.

| Command and attempt | Exit | Actual result |
| --- | ---: | --- |
| `git status --short --branch --untracked-files=all` | 0 | On `main` tracking `origin/main`. Existing T008-A and T008-B working-tree changes present. |
| `& $python313 --version` | 0 | Python 3.13.17. |
| `& $python313 -m venv .venv` | 0 | Local environment created. |
| `-m pip --isolated --disable-pip-version-check install --no-cache-dir --only-binary=:all: --index-url https://pypi.org/simple --timeout 10 --retries 0 sqlglot==30.40.0 pytest==9.2.0` | 1 | Default sandbox returned “No matching distribution found for sqlglot==30.40.0”. |
| Same pip command with narrowly scoped PyPI download approval | 0 | Installed the two packages and their five dependencies using wheels. |
| `-m pip freeze` | 0 | Seven packages, all matched the reviewed lock. |
| `-m pip check` | 0 | No broken requirements found. |
| `-m pip --isolated --disable-pip-version-check install --no-index -r tests/feasibility/requirements-static.txt` | 0 | All pinned requirements already satisfied in the venv. |
| `git check-ignore .venv/Scripts/python.exe` | 0 | Venv executable ignored. |

The version and environment check exited 0 and printed `3.13.17 True 30.40.0 9.2.0` then `>=3.9 >=3.10`.

```powershell
& .\.venv\Scripts\python.exe -c "import sys, sqlglot, pytest; from importlib.metadata import metadata; print(sys.version.split()[0], sys.prefix != sys.base_prefix, sqlglot.__version__, pytest.__version__); print(metadata('sqlglot')['Requires-Python'], metadata('pytest')['Requires-Python'])"
```

## Test runs and corrections

| Exact arguments after the venv Python prefix | Attempt | Exit | Pytest result |
| --- | --- | ---: | --- |
| `-m pytest -q -s tests/feasibility/test_static.py -k 'not enterprise' --durations=5` | Initial | 1 | 2 failed, 15 passed, 2 deselected in 0.30 s. |
| `-m pytest -q -s tests/feasibility/test_static.py -k enterprise --durations=5` | Initial | 1 | 1 failed, 1 passed, 17 deselected in 0.27 s. |
| `-m pytest -q -s tests/feasibility/test_static.py -k 'not enterprise' --durations=5` | Schema applied, template display still failing | 1 | 2 failed, 17 passed, 2 deselected in 0.37 s. |
| `-m pytest -q -s tests/feasibility/test_static.py -k enterprise --durations=5` | Timestamp vocabulary corrected | 0 | 2 passed, 19 deselected in 0.19 s. |
| `-m pytest -q -s tests/feasibility/test_static.py --durations=10` | Combined before template display fix | 1 | 2 failed, 19 passed in 0.41 s. |
| `-m pytest -q -s tests/feasibility/test_static.py -k 'not enterprise' --durations=5` | Final core | 0 | 22 passed, 2 deselected in 0.26 s. |
| `-m pytest -q -s tests/feasibility/test_static.py -k enterprise --durations=5` | Final enterprise | 0 | 2 passed, 22 deselected in 0.23 s. |
| `-m pytest -q -s tests/feasibility/test_static.py --durations=10` | Final combined | 0 | 24 passed, 0 failed, 0 skipped in 0.32 s. Shell tool wall time was 1.723 s. |

- The first short and long runs found the expected relations, scopes and correlation, but suppressed the fan-out finding because the base SELECTs had unqualified columns and the test invocation omitted the protocol's planned schema. The corrected run supplies the independently written [schema](../tests/feasibility/fixtures/static/anchor-schema.json). A separate test still requires the finding to be withheld without that schema, while keeping the independent statement's finding.
- The next core run found the fan-out clause, but displayed the unaliased unresolved relation under SQLGlot's synthetic `?` name. The diagnostic now shows its original template text unless there is an explicit alias. Coverage stays partial and the source list stays empty for that statement.
- The enterprise test expected date addition and truncation under `DateAdd` and `DateTrunc` node names. The pinned parser actually emits `TimestampAdd` and `TimestampTrunc`. The test now asserts both observed node types. The fixture, binding, gap and finding expectations stayed in force.

## Fixtures and observed output

Source, scope, gap and finding expectations are recorded as assertions in the [test oracle](../tests/feasibility/test_static.py), written before evaluation. The short controls are inline there. The fixture file hashes below are raw SHA-256. An additional CRLF input conversion is exercised during the long-chain case.

| Fixture | Lines | SHA-256 |
| --- | ---: | --- |
| [Anchor SQL](../tests/feasibility/fixtures/static/anchor.sql) | 16 | `5bd2b393470773883f9440f039449f7f9dd3365a87479c336e5caed91e7632e7` |
| [Anchor schema](../tests/feasibility/fixtures/static/anchor-schema.json) | 6 | `52da601ad257cd541a29386623913b3efce3b85652ca38a05153460586f9626b` |
| [Long chain SQL](../tests/feasibility/fixtures/static/long_chain.sql) | 235 | `ef3b51d3abba7407fb71e12195b1d8bb95f509b832f9b605bb31dac84210c41e` |
| [Enterprise SQL](../tests/feasibility/fixtures/static/enterprise.sql) | 226 | `3e9edbd84f1cc630f5cce11ba97ce5e9226747b428af2ba1ed29cec4277273c5` |

The CRLF variant input hash was `8270b44f77df852bd1d83fd99fcb557fb6498452abc7a776fdc253a3994628ed`. The test file containing the inline controls and oracle had SHA-256 `bbe30294cfefbba73297dfb2a388d2e1876b1b58d60a213fa6141c830def8080`.

### Short script and long-chain control

- Statement 1 reported five scopes in the short script and 49 in the long chain. Candidates were `ops.events`, `ops.members` and `ops.orders`. Outer `a` resolved to orders, inner `a` to members, and `m.customer_id` in the EXISTS scope to the inner CTE. All 43 named chain links matched the labels.
- Statement 1 reported the conditional fan-out at `ON active.customer_id = a.customer_id`, linked to `SUM(a.amount)`, with `:min_amount` unbound. Statement 2 reported `{{ relation }}` as unresolved and a structural star. Statement 3 was complete within the probe profile and retained the `i.*` finding on `ops.independent`. This matched four of four expected named relation candidates for each script, with no extra names.

### Enterprise script

- The parcel scorecard's main statement produced 20 scopes and eight of eight labelled relation candidates, with no extras. The candidates were `logistics.parcels`, `logistics.scan_events`, `reference.service_history`, `compliance.eligibility`, `compliance.site_checks`, `reference.route_allocations`, `compliance.manual_holds` and `reference.reporting_calendar`. The independent statement resolved `reference.yard_directory` and retained its `sites.*` finding.
- Labeled source bindings through both UNION ALL arms, the derived cards relation and the policy CTE matched. `o.parcel_id` and `o.event_day` in the eligibility EXISTS correlated to `parcel_outcomes`. The main report flagged exactly two dependency gaps, `:period_start` inside `parcel_events` and `{{ policy_targets }}` inside `policy_baseline`. The template received no candidate relation or assumed value.
- The two main conditional findings matched their clause and scope labels. In `inspected`, `sc.result = 'pass'` can exclude unmatched rows after the LEFT JOIN. In `labelled_route_units`, `ON a.route_id = d.route_id` can repeat contributions to `SUM(d.measured_units)`. CASE, temporal conditions, cast/date expressions, windows, grouping and UNION ALL were present in the parsed query. This run assessed dependency discovery and the selected rules for those scopes.

Seven of seven prelabelled finding locations across the three main fixtures matched the required clause snippet and enclosing scope. Five nonfinding rule controls, including the NULL guard and known unique join key, produced zero findings. All three fixture reports matched byte-for-byte across two in-process calls. The final run emitted these SHA-256 values for their canonical JSON.

| Anchor | Long chain | Enterprise |
| --- | --- | --- |
| `aa8061605579af75259c943731a1eaa56412e2e6e313b88e60e90e5d9e612c1d` | `546a587ffa4f650f578110e09e84e80e975f4acd9ea259e66c6f7dcbb09d27cf` | `16bd8402437d06274e643daa203bae707f7c26fc79af436bd667745c7ee6b5cf` |

One in-process timing pass using `perf_counter()` measured 25.897 ms for the first anchor call, 14.451 ms for the CRLF chain and 13.975 ms for the enterprise script. These observations include one first call and cannot establish comparative or production latency. Each report can be regenerated with the commands below. All three exited 0 in separate invocations.

```powershell
& .\.venv\Scripts\python.exe tests/feasibility/static_probe.py tests/feasibility/fixtures/static/anchor.sql --schema tests/feasibility/fixtures/static/anchor-schema.json
& .\.venv\Scripts\python.exe tests/feasibility/static_probe.py tests/feasibility/fixtures/static/long_chain.sql --schema tests/feasibility/fixtures/static/anchor-schema.json
& .\.venv\Scripts\python.exe tests/feasibility/static_probe.py tests/feasibility/fixtures/static/enterprise.sql
```

## Limits and decision

Use SQLGlot provisionally for parsing, scope discovery and deterministic rules. Keep source candidates distinct from catalog-confirmed base tables. Qualified bindings identify the relation or scope and require schema to verify column existence and types. The parser can retain a simple whole-relation template, while expression templates, templates inside qualified names, identifier markers, ambiguous columns, unsupported session statements, procedural block boundaries and semi-join source coverage receive gaps. Some Databricks constructs were parsed for shape only. The two risk rules intentionally omit compound and more complex cases beyond their controls. Locations use statement, scope and an AST-rendered fragment. Exact offsets, independent reviewer effectiveness and running this SQL on Databricks remain unverified.

Next, subject to owner authorization, run experiment 2 as T009-B. Install the pinned DuckDB dependency locally and implement `tests/feasibility/test_native_diagnostics.py` for the approved sales join, the warehouse WHERE case, its renamed variant and the preservation controls. Require exact typed baseline equality and independent per-key and per-group reconciliation. [Generic native protocol](../docs/planning/feasibility-experiments.md#2-generic-baseline-and-contribution-reconciliation)
