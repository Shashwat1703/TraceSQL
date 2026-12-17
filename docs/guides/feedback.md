# Feedback storage and owner access

The shared header offers **Share Feedback** in local and public demo mode. The form sends the chosen category, required comments, optional star rating and optional email, plus an identifier for the current page. The server adds the installed TraceSQL version and a UTC timestamp. The automatic context consists of those three metadata fields. The form asks users to keep SQL, datasets, business keys and diagnostic details out of their comments.

## Enable feedback

Set `TRACESQL_FEEDBACK_DIR` to the absolute path of an existing, private, writable directory outside the checkout and any served files. TraceSQL creates `feedback.sqlite3` in that directory on the first accepted submission. Keep the directory and database accessible only to the service account and the owner operating the CLI. Use a directory with mode `0700` and a database with mode `0600` on POSIX. On Windows, restrict access using filesystem ACLs before enabling storage. Protect SQLite journal files and any exports with the same permissions.

Set `TRACESQL_FEEDBACK_RETENTION_DAYS` to a whole number from 1 through 365. The default is 90 days. The server removes expired rows before writing, and the owner CLI prunes before exporting. Schedule the `prune` command at an interval appropriate to the retention policy so expiration continues during idle periods. Apply the same policy to any backups and exports.

The host must mount a durable, private volume that survives restarts and redeployments and supports SQLite file locking. This setup targets one application process. Keep feedback disabled on ephemeral-only hosts. A multi-instance deployment needs a storage and rate-limiting design shared across instances. Missing, invalid, inaccessible or full storage returns a feedback-unavailable message while the rest of the application stays usable.

For an HTTPS reverse proxy, set `TRACESQL_FEEDBACK_ORIGIN` to the exact browser origin, such as `https://feedback.example.test`, without a trailing slash. Apply a request body limit, timeouts and per-client rate limits at the edge for `POST /api/feedback`. Configure trusted proxy handling before using forwarded client addresses. With proxy headers disabled the app rates the immediate peer, so a shared proxy can exhaust the five-attempt limit for everyone behind it. Exclude feedback request bodies and contact details from proxy, application and telemetry logs.

## Limits and retrieval

The write endpoint accepts JSON up to 16 KiB. Comments are limited to 2,000 characters and email to 254. The in-memory limit is five attempts per peer and 60 overall per rolling ten minutes per process. It counts admitted invalid submissions and resets on restart. Peer addresses are used transiently for this limit. The database holds at most 10,000 unexpired entries.

Run the owner CLI under an account with access to the private directory and the same directory and retention settings as the web process. Export writes JSON Lines to standard output. Redirect it only to a private destination.

```console
python -m tracesql.web.feedback export
python -m tracesql.web.feedback prune
```

The HTTP interface is write-only. CLI access is controlled by the host account and filesystem permissions.
