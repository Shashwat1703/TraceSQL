import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlsplit

import pytest
import uvicorn
from playwright.sync_api import expect

from tracesql.web import feedback, feedback_api
from tracesql.web.app import create_app


VALID = {"category": "General Feedback", "comments": "Synthetic feedback", "page": "static_xray"}


@pytest.fixture
def serve_feedback(monkeypatch, tmp_path):
    store = tmp_path / "owner"
    store.mkdir(mode=0o700)
    monkeypatch.delenv("TRACESQL_FEEDBACK_ORIGIN", raising=False)
    monkeypatch.setenv("TRACESQL_FEEDBACK_RETENTION_DAYS", "30")

    def start(*, mode="local", directory=store):
        if directory is None:
            monkeypatch.delenv("TRACESQL_FEEDBACK_DIR", raising=False)
        else:
            monkeypatch.setenv("TRACESQL_FEEDBACK_DIR", str(directory))
        listener = socket.socket()
        listener.bind(("127.0.0.1", int(os.environ.get("TRACESQL_FEEDBACK_TEST_PORT", "0"))))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(
            create_app(mode), log_level="warning", lifespan="off", proxy_headers=False,
        ))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        workers.append((server, thread, listener))
        deadline = monotonic() + 5
        while not server.started and thread.is_alive() and monotonic() < deadline:
            sleep(.02)
        assert server.started
        return origin, store

    workers = []
    yield start
    for server, thread, listener in workers:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()


def request(origin, method="POST", payload=VALID, *, headers=None, body=None, chunked=False):
    connection = http.client.HTTPConnection(urlsplit(origin).netloc, timeout=8)
    try:
        if body is None:
            body = json.dumps(payload)
        connection.request(method, "/api/feedback", body=body, encode_chunked=chunked,
                           headers={"Content-Type": "application/json", **(headers or {})})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), json.loads(response.read())
    finally:
        connection.close()


@pytest.mark.parametrize("overrides", [
    {"comments": ""}, {"comments": "   "}, {"comments": "x" * 2001}, {"comments": "\ud800"},
    {"category": "Misc"}, {"page": "/static-xray?sql=private"}, {"email": "invalid@example"},
    {"email": "a" * 245 + "@example.com"}, {"rating": True}, {"rating": 0}, {"rating": 6},
    {"sql": "sentinel"}, {"dataset": "sentinel"}, {"businessKey": "sentinel"}, {"diagnostic": {}},
    {"application_version": "spoofed"}, {"submitted_at": "spoofed"},
])
def test_only_bounded_feedback_fields_are_accepted(overrides):
    with pytest.raises(ValueError):
        feedback_api.fields_from(json.dumps({**VALID, **overrides}).encode())


def test_valid_boundaries_and_normalization():
    assert feedback_api.fields_from(json.dumps({**VALID, "comments": "x" * 2000}).encode()) == {
        **VALID, "comments": "x" * 2000, "email": None, "rating": None,
    }
    assert feedback_api.fields_from(json.dumps({
        **VALID, "rating": 5, "comments": " First\r\nSecond ", "email": " owner@example.test ",
    }).encode()) == {**VALID, "rating": 5, "comments": "First\nSecond", "email": "owner@example.test"}


def test_public_write_only_endpoint_and_abuse_controls(serve_feedback):
    origin, _ = serve_feedback(mode="public-demo")
    assert request(origin, "GET")[0] == 405
    assert request(origin, headers={"Origin": "https://cross-site.example"})[0] == 403
    assert request(origin, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert request(origin, headers={"Content-Type": "text/plain"})[0] == 415
    assert request(origin, body=iter([b"x" * 8192] * 3), chunked=True)[0] == 413
    assert request(origin, body="invalid JSON")[0] == 422
    assert request(origin, payload={**VALID, "sql": "PRIVATE_SENTINEL"})[0] == 422
    code, headers, reply = request(origin, headers={"Origin": origin})
    assert (code, headers["cache-control"]) == (201, "no-store")
    assert set(reply) == {"message"}
    assert request(origin)[0] == 201
    code, headers, _ = request(origin, headers={"X-Forwarded-For": "192.0.2.1"})
    assert (code, headers["retry-after"]) == (429, "600")


def test_global_limit_and_expiry(monkeypatch):
    now = 0
    monkeypatch.setattr(feedback_api, "monotonic", lambda: now)
    limit = feedback_api.SubmissionLimit()
    for peer in range(feedback_api.GLOBAL_LIMIT):
        assert limit.allow(str(peer))
    assert not limit.allow("new client")
    now = feedback_api.WINDOW_SECONDS
    assert limit.allow("new client")
    assert set(limit.counts) == {"new client"}


@pytest.mark.parametrize("configured", [False, True])
def test_unavailable_storage_is_safe(serve_feedback, configured, tmp_path):
    directory = tmp_path / "missing" if configured else None
    origin, store = serve_feedback(directory=directory)
    code, headers, body = request(origin)
    assert (code, body) == (503, {"message": "Feedback storage is unavailable."})
    assert headers["cache-control"] == "no-store"
    assert not list(store.iterdir())
    assert not (tmp_path / "missing").exists()


def test_storage_cap_retention_and_owner_export(monkeypatch, tmp_path):
    directory = tmp_path / "owner"
    directory.mkdir(mode=0o700)
    monkeypatch.setenv("TRACESQL_FEEDBACK_DIR", str(directory))
    monkeypatch.setenv("TRACESQL_FEEDBACK_RETENTION_DAYS", "7")
    monkeypatch.setattr(feedback, "RECORD_LIMIT", 2)
    store = feedback.FeedbackStore.from_env()
    fields = feedback_api.fields_from(json.dumps(VALID).encode())
    assert store.submit(fields, "test-version")
    assert store.submit({**fields, "comments": "Second record"}, "test-version")
    assert not store.submit(fields, "test-version")
    database = directory / "feedback.sqlite3"
    with closing(sqlite3.connect(database)) as db, db:
        expired = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
        db.execute("UPDATE feedback SET submitted_at = ? WHERE id = 1", (expired,))
    assert store.submit({**fields, "comments": "Third record"}, "test-version")
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE feedback SET submitted_at = ? WHERE id = 2", (expired,))
    exported = subprocess.run(
        [sys.executable, "-m", "tracesql.web.feedback", "export"],
        check=True, capture_output=True, text=True,
    )
    row = json.loads(exported.stdout)
    timestamp = datetime.fromisoformat(row.pop("submitted_at"))
    assert timestamp.tzinfo == timezone.utc
    assert row == {**fields, "comments": "Third record", "application_version": "test-version"}
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT COUNT(*) FROM feedback").fetchone() == (1,)


def test_storage_refuses_served_assets():
    assets = Path(feedback.__file__).resolve().with_name("static")
    with pytest.raises(OSError, match="served assets"):
        feedback.FeedbackStore(assets, 30).connect(create=True)


def capture(page, filename):
    if directory := os.environ.get("TRACESQL_UI_SCREENSHOTS"):
        page.evaluate("document.fonts.ready")
        page.screenshot(path=Path(directory) / filename, scale="css", animations="disabled")


def test_feedback_modal_and_real_submission(browser, serve_feedback):
    origin, store = serve_feedback()
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        errors, payloads = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: payloads.append(req.post_data_json) if req.url.endswith("/api/feedback") else None)
        for path in ("/", "/examples", "/documentation", "/data-debugger", "/static-xray?review=workspace-only"):
            assert page.goto(origin + path).ok
            expect(page.get_by_role("button", name="Share Feedback")).to_be_visible()
            expect(page.locator("#feedback-dialog")).to_be_hidden()
        editor = page.locator(".cm-content")
        editor.fill("SELECT 41 AS workspace_only;")
        trigger = page.get_by_role("button", name="Share Feedback")
        trigger.focus()
        page.keyboard.press("Enter")
        modal = page.get_by_role("dialog", name="Share Feedback")
        expect(modal).to_be_visible()
        expect(modal).to_have_accessible_description("The TraceSQL owner can read your submission. It includes your entries, this page’s name, the TraceSQL version, and the submission time. Keep SQL, datasets, business keys, and diagnostic details out of your comments.")
        close = modal.get_by_role("button", name="Close")
        send = modal.locator('button[type="submit"]')
        expect(close).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(send).to_be_focused()
        page.keyboard.press("Tab")
        expect(close).to_be_focused()
        page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
        expect(editor).to_have_text("SELECT 41 AS workspace_only;")
        trigger.click()
        send.click()
        category = modal.get_by_label("Category")
        expect(category).to_be_focused()
        category.select_option("Analysis Accuracy")
        comments = modal.get_by_label("Comments")
        comments.fill("  ")
        send.click()
        expect(comments).to_be_focused()
        assert comments.evaluate("el => el.validationMessage") == "Enter a comment."
        assert not payloads
        rating = modal.get_by_role("radio", name="1 star", exact=True)
        rating.focus()
        page.keyboard.press("Space")
        page.keyboard.press("ArrowRight")
        expect(modal.get_by_role("radio", name="2 stars")).to_be_checked()
        modal.get_by_role("button", name="Clear rating").click()
        expect(modal.get_by_role("radio", checked=True)).to_have_count(0)
        comments.fill("The finding explanation was easy to follow.")
        modal.get_by_label("Email").fill("reviewer@example.test")
        capture(page, "feedback-form-1440x900.png")

        pending = []
        page.route("**/api/feedback", lambda route: pending.append(route))
        with page.expect_request(lambda req: req.url.endswith("/api/feedback")) as outgoing:
            send.click()
        assert "referer" not in outgoing.value.all_headers()
        expect(modal.get_by_role("status")).to_have_text("Sending feedback…")
        expect(send).to_be_disabled()
        pending[0].fulfill(status=503, json={"message": "Feedback storage is unavailable."})
        expect(modal.get_by_role("alert")).to_have_text("Feedback storage is unavailable.")
        expect(comments).to_have_value("The finding explanation was easy to follow.")
        capture(page, "feedback-failure-1440x900.png")
        page.unroute("**/api/feedback")
        with page.expect_response(lambda response: response.url.endswith("/api/feedback")) as submission:
            send.click()
        assert submission.value.status == 201
        expect(modal.get_by_role("status")).to_have_text("Thank you. Your feedback was sent.")
        done = modal.get_by_role("button", name="Done")
        expect(done).to_be_focused()
        capture(page, "feedback-success-1440x900.png")
        done.click()
        expect(trigger).to_be_focused()
        expect(editor).to_have_text("SELECT 41 AS workspace_only;")
        row = {**VALID, "comments": "The finding explanation was easy to follow.", "rating": None,
               "category": "Analysis Accuracy", "email": "reviewer@example.test"}
        assert payloads == [row, row]
        assert not errors
    with closing(sqlite3.connect(store / "feedback.sqlite3")) as db:
        db.row_factory = sqlite3.Row
        records = [dict(record) for record in db.execute("SELECT * FROM feedback")]
    assert len(records) == 1
    assert {field: records[0][field] for field in row} == row
    assert datetime.fromisoformat(records[0]["submitted_at"]).tzinfo == timezone.utc
    assert records[0]["application_version"] == feedback_api.version("tracesql")
    assert set(records[0]) == {*row, "id", "application_version", "submitted_at"}


@pytest.mark.parametrize("size", [(1920, 1080), (1366, 768), (390, 650)])
def test_feedback_layout_and_debugger_state(browser, serve_feedback, size):
    width, height = size
    origin, _ = serve_feedback()
    with browser.new_context(viewport={"width": width, "height": height}) as context:
        page = context.new_page()
        assert page.goto(origin + "/data-debugger").ok
        editor = page.locator(".cm-content")
        editor.fill("SELECT 42 AS debugger_only;")
        trigger = page.get_by_role("button", name="Share Feedback")
        assert trigger.evaluate("el => getComputedStyle(el).position") == "static"
        assert trigger.bounding_box()["y"] + trigger.bounding_box()["height"] <= page.locator("#main").bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        trigger.click()
        box = page.get_by_role("dialog", name="Share Feedback").bounding_box()
        assert box["width"] < width and box["height"] < height
        capture(page, f"feedback-debugger-{width}x{height}.png")
        page.get_by_role("button", name="Close", exact=True).click()
        expect(trigger).to_be_focused()
        expect(editor).to_have_text("SELECT 42 AS debugger_only;")
