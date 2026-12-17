"""Bounded write-only HTTP interface for feedback."""

import asyncio
import json
import os
import re
import sqlite3
from collections import Counter, deque
from importlib.metadata import version
from time import monotonic

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

from .feedback import CATEGORIES, COMMENT_LIMIT, EMAIL_LIMIT, PAGES, FeedbackStore


BODY_LIMIT = 16 * 1024
WINDOW_SECONDS = 10 * 60
CLIENT_LIMIT = 5
GLOBAL_LIMIT = 60
FIELDS = {"page", "rating", "category", "comments", "email"}
EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")


class SubmissionLimit:
    def __init__(self):
        self.attempts = deque()
        self.counts = Counter()

    def allow(self, client):
        now = monotonic()
        while self.attempts and self.attempts[0][0] <= now - WINDOW_SECONDS:
            _, expired = self.attempts.popleft()
            self.counts[expired] -= 1
            if not self.counts[expired]:
                del self.counts[expired]
        if len(self.attempts) >= GLOBAL_LIMIT or self.counts[client] >= CLIENT_LIMIT:
            return False
        self.attempts.append((now, client))
        self.counts[client] += 1
        return True


def reply(status, message, headers=None):
    return JSONResponse({"message": message}, status, headers={"Cache-Control": "no-store", **(headers or {})})


def fields_from(body):
    try:
        fields = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ValueError("Enter feedback using the feedback form.") from None
    if not isinstance(fields, dict) or fields.keys() - FIELDS:
        raise ValueError("The form contained unexpected fields.")
    page = fields.get("page")
    if not isinstance(page, str) or page not in PAGES:
        raise ValueError("Open the form from a TraceSQL page.")
    category = fields.get("category")
    if category not in CATEGORIES:
        raise ValueError("Choose a feedback category.")
    rating = fields.get("rating")
    if rating is not None and (type(rating) is not int or not 1 <= rating <= 5):
        raise ValueError("Choose a rating from 1 to 5 stars or leave it blank.")
    comments = fields.get("comments")
    if not isinstance(comments, str) or len(comments) > COMMENT_LIMIT:
        raise ValueError(f"Enter comments of up to {COMMENT_LIMIT} characters.")
    comments = comments.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not comments or CONTROL.search(comments):
        raise ValueError("Enter comments using readable text.")
    email = fields.get("email")
    if email is not None:
        if not isinstance(email, str) or len(email) > EMAIL_LIMIT or CONTROL.search(email):
            raise ValueError("Enter a valid email address or leave it blank.")
        email = email.strip()
        if email and not EMAIL.fullmatch(email):
            raise ValueError("Enter a valid email address or leave it blank.")
    return dict(rating=rating, category=category, comments=comments, email=email or None, page=page)


def submission_endpoint():
    try:
        store = FeedbackStore.from_env()
    except ValueError:
        store = None
    app_version = version("tracesql")
    public_origin = os.environ.get("TRACESQL_FEEDBACK_ORIGIN")
    limit = SubmissionLimit()

    async def submit_feedback(request: Request):
        origin = request.headers.get("origin")
        expected_origin = public_origin or f"{request.url.scheme}://{request.url.netloc}"
        if (origin is not None and origin != expected_origin) or request.headers.get("sec-fetch-site") == "cross-site":
            return reply(403, "Open the feedback form on this TraceSQL site.")
        if store is None:
            return reply(503, "Feedback storage is unavailable.")
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            return reply(415, "Send feedback using the feedback form.")
        client = request.client.host if request.client else "unknown"
        if not limit.allow(client):
            return reply(429, "Too many feedback attempts. Try again in 10 minutes.",
                         {"Retry-After": str(WINDOW_SECONDS)})
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > BODY_LIMIT:
                        return reply(413, "The feedback submission is too large.")
                    body.extend(chunk)
        except TimeoutError:
            return reply(408, "The submission took too long. Try again.")
        except ClientDisconnect:
            return reply(400, "The submission was interrupted.")
        try:
            fields = fields_from(body)
        except ValueError as error:
            return reply(422, str(error))
        try:
            saved = await run_in_threadpool(store.submit, fields, app_version)
        except (OSError, sqlite3.Error):
            saved = False
        if not saved:
            return reply(503, "Feedback storage is unavailable.")
        return reply(201, "Thank you. Your feedback was sent.")

    return submit_feedback
