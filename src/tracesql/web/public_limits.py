"""Per-process public HTTP admission. Deploy behind a connection-limited ingress."""

import asyncio

from fastapi.exception_handlers import http_exception_handler
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

BODY_BYTES = 40 * 1024


async def missing_route(request, exc):
    # A client may still be sending the body when routing rejects the URL. Finish
    # a small upload before closing so a TCP reset does not swallow the HTTP 404.
    if request.method == "POST":
        size = 0
        try:
            async with asyncio.timeout(2):
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > BODY_BYTES:
                        return JSONResponse({"detail": "Request is too large."}, 413)
        except (TimeoutError, ClientDisconnect):
            return JSONResponse({"detail": "Submission interrupted."}, 408)
    return await http_exception_handler(request, exc)


class PublicRequestLimit:
    def __init__(self, app, maximum=16):
        self.app = app
        self.maximum = maximum
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # A single ASGI event loop owns this counter. Admission never waits for a slot.
        if self.active >= self.maximum:
            response = JSONResponse({"error": {"code": "server_busy", "message": "Try again shortly."}},
                                    status_code=503, headers={"Cache-Control": "no-store", "Retry-After": "1"})
            return await response(scope, receive, send)
        self.active += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.active -= 1
