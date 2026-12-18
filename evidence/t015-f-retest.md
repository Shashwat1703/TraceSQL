# T015-F focused checkpoint retest

**Development checkpoint APPROVE. Public release HOLD.** Reviewed the uncommitted candidate over main at 4053e56 against the [T015-R findings](t015-r.md). Review edits were limited to this evidence record.

## Independent results

The following focused command passed 35 tests in 15.31 seconds on Windows, with short temporary paths for pip and pytest and no request retries.

```console
python -m pytest -qs tests/frontend/test_public_shipping.py tests/shipping/test_web_wheel.py tests/frontend/test_debugger_api.py::test_debugger_rejects_untrusted_origins_public_input_and_paths tests/frontend/test_debugger_api.py::test_cross_origin_partial_upload_receives_forbidden
```

- Source inspection traced the integrity check through the launcher constructor before the first startup smoke. The walker uses lstat, checks every directory before descent, rejects symlink modes, hard-linked files, unsafe ownership/modes, ACLs and capabilities, and hashes paths, modes and file contents. Nested content and inventory mutations changed the digest in the targeted suite.
- Additional in-memory negative controls supplied writable entries, access/default ACLs, file capabilities, missing/stacked/nested mounts, and absent or mismatched digests. All were refused. An integrity error prevented supervisor invocation. These checks exercised policy decisions using simulated Linux metadata. Actual kernel enforcement remains a host gate.
- Both environment-selected factories refused live public mode. The private candidate factory retains sandbox preflight. Public debugger actions returned 404 and cross-origin local actions returned 403. The split-body local request received its refusal on real TCP. The earlier 10054 HTTPS teardown observation remains unexplained. Prior Edge evidence covers delayed logo decode, local functionality and private feedback. The historical integrated run passed 753 tests with three Linux skips. [Earlier verification](t015-f.md)
- The installed versions were setuptools 84.1.0, Pillow 13.0.0 and esbuild 0.28.1. Pip reported no broken requirements. The T015-F advisory scans cover the reviewed findings. A clean target dependency and OS audit is still required. The fresh wheel passed the byte comparison against the web modules, templates, assets and fixtures. Its SHA-256 was `8069d709bc163b10b6097f1c12491c5549b58256ddcdb44c991f72a94236ee2a`.

## Public acceptance

Keep public live analysis disabled. Under the actual unprivileged Linux service identity verify the administrator-protected digest and image backing file, immutable mount and namespace, launcher package provenance and cgroup limits. Require all three Linux boundary tests to pass and independently measure deadline expiry, process-tree teardown and slot recovery. A stalled kernel wait still needs service watchdog recovery. Verify ingress/TLS, request and log privacy, and private feedback durability before release. [Operator checklist](../docs/guides/public-shipping.md)

The owner approved closure of T015 as a development checkpoint and authorized the Git checkpoint. The public release HOLD and Linux acceptance requirements remain in force.
