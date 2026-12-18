"""HTTP admission for the opt-in, isolated public parser."""

import asyncio
import json
from threading import Event
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Request
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, Response

from ..static_limits import INPUT_BYTES
from .feedback_api import SubmissionLimit, WINDOW_SECONDS
from .public_limits import BODY_BYTES
from .public_supervisor import JOB_SECONDS, WorkerUnavailable, sandbox_command, supervise


def reject(status, code, message, retry=None):
    headers = {"Cache-Control": "no-store"}
    if retry:
        headers["Retry-After"] = str(retry)
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers)


def endpoint(origin):
    address = urlsplit(origin or "")
    if (address.scheme != "https" or not address.hostname or address.username is not None
            or origin != f"https://{address.netloc}"):
        raise ValueError("Configure TRACESQL_PUBLIC_ORIGIN as the exact HTTPS origin.")
    command = sandbox_command()
    # Exercise the exact runtime and kernel policy before registering a live endpoint.
    smoke = supervise(command, b'{"sql":"SELECT 1"}', monotonic() + JOB_SECONDS, Event())
    if json.loads(smoke).get("status") != "completed":
        raise RuntimeError("The isolated public parser failed its startup check.")
    attempts = SubmissionLimit()
    active = False

    async def run(request: Request):
        nonlocal active
        if not attempts.allow(request.client.host if request.client else "unknown"):
            return reject(429, "rate_limit", "Try again later.", WINDOW_SECONDS)
        if (request.headers.getlist("origin") != [origin]
                or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"):
            return reject(403, "origin_required", "Open the public workbench to submit SQL.")
        if (request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
                or "content-encoding" in request.headers):
            return reject(415, "json_required", "Send uncompressed UTF-8 JSON.")
        lengths = request.headers.getlist("content-length")
        if lengths:
            length = lengths[0]
            if (len(lengths) != 1 or "transfer-encoding" in request.headers
                    or not length.isascii() or not length.isdecimal()):
                return reject(400, "invalid_length", "Invalid request length.")
            if len(length) > 5 or int(length) > BODY_BYTES:
                return reject(413, "request_body_limit", "The request exceeds the input budget.")
        if active:
            return reject(503, "server_busy", "Try again shortly.", 1)
        active = True
        cancelled = Event()
        try:
            deadline = monotonic() + JOB_SECONDS
            async with asyncio.timeout(JOB_SECONDS):
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > BODY_BYTES:
                        return reject(413, "request_body_limit", "The request exceeds the input budget.")
                    body.extend(chunk)
                job = json.loads(body.decode("utf-8"))
                if (not isinstance(job, dict) or job.keys() - {"sql", "expected_grain"}
                        or not isinstance(job.get("sql"), str)):
                    return reject(422, "invalid_request", "Provide SQL and optional expected grain.")
                if len(job["sql"].encode("utf-8")) > INPUT_BYTES:
                    return reject(413, "sql_limit", "SQL exceeds the input budget.")
                grain = job.get("expected_grain")
                if grain is not None and (not isinstance(grain, list) or len(grain) > 32 or
                                          any(not isinstance(x, str) or len(x) > 128 for x in grain)):
                    return reject(422, "invalid_request", "Invalid expected grain.")
                task = asyncio.create_task(asyncio.to_thread(supervise, command, body, deadline, cancelled))
                try:
                    while not task.done():
                        await asyncio.wait({task}, timeout=.05)
                        if not task.done() and await request.is_disconnected():
                            raise ClientDisconnect()
                    report = task.result()
                finally:
                    cancelled.set()
                    # Keep admission closed while the supervisor kills and reaps the job.
                    await asyncio.gather(task, return_exceptions=True)
                return Response(report, media_type="application/json", headers={"Cache-Control": "no-store"})
        except TimeoutError:
            return reject(504, "timeout", "The public analysis deadline expired.")
        except ClientDisconnect:
            return reject(400, "disconnected", "Submission interrupted.")
        except (UnicodeError, ValueError, RecursionError):
            return reject(400, "invalid_json", "Provide valid UTF-8 JSON.")
        except (WorkerUnavailable, OSError):
            return reject(503, "worker_unavailable", "Public analysis is temporarily unavailable.")
        finally:
            cancelled.set()
            active = False

    return run
