"""Trusted-local HTTP adapter for the frozen static analyzer."""

import asyncio
import ipaddress
import json
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..static import analyze
from ..static_limits import INPUT_BYTES

# Allow JSON Unicode escapes for SQL and the maximum declared grain, plus framing.
BODY_LIMIT = 6 * (INPUT_BYTES + 32 * 128) + 1024


def local_origin(request):
    try:
        if not request.client or not ipaddress.ip_address(request.client.host).is_loopback:
            return False
        host = request.headers.get("host", "")
        origin = urlsplit(request.headers.get("origin", ""))
        return (
            origin.scheme == request.url.scheme == "http"
            and origin.netloc == host
            and origin.hostname in {"127.0.0.1", "localhost", "::1"}
            and not origin.username and not origin.password
            and not (origin.path or origin.query or origin.fragment)
            and request.headers.get("sec-fetch-site", "same-origin") == "same-origin"
        )
    except ValueError:
        return False


def error(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status,
                        headers={"Cache-Control": "no-store"})


async def analyze_request(request: Request):
    submitted, failure = await local_json(request, BODY_LIMIT)
    if failure is not None:
        return failure
    if (not isinstance(submitted, dict) or submitted.keys() - {"sql", "expected_grain"}
            or not isinstance(submitted.get("sql"), str)):
        return error(422, "invalid_request", "Provide SQL text and an optional expected_grain array.")
    # The engine validates UTF-8 SQL bytes and grain syntax and emits canonical rejections.
    report = await run_in_threadpool(analyze, submitted["sql"], expected_grain=submitted.get("expected_grain"))
    return Response(report.to_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


async def local_json(request, body_limit):
    if not local_origin(request):
        # Closing with unread input can reset a Windows loopback connection
        # before the browser receives the refusal. Discard only a small envelope.
        try:
            async with asyncio.timeout(1):
                received = 0
                async for chunk in request.stream():
                    received += len(chunk)
                    if received >= 40960:
                        break
        except (TimeoutError, ClientDisconnect):
            pass
        return None, error(403, "local_origin_required", "Open the loopback workbench to submit an investigation.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return None, error(415, "json_required", "Send the investigation as JSON.")

    envelope_error = error(413, "request_body_limit", "The request exceeds the HTTP input budget.")
    length = request.headers.get("content-length")
    if length is not None:
        if not length.isascii() or not length.isdecimal():
            return None, error(400, "invalid_content_length", "The request length is invalid.")
        if len(length) > len(str(body_limit)) or int(length) > body_limit:
            return None, envelope_error
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > body_limit:
                return None, envelope_error
            body.extend(chunk)
        submitted = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError, ClientDisconnect):
        return None, error(400, "invalid_json", "Send a valid UTF-8 JSON object.")
    return submitted, None
