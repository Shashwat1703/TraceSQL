"""Review-only smoke using one approved parcel report at the worker boundary."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch
from zipfile import ZipFile

import uvicorn
from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("wheel", type=Path)
parser.add_argument("--openssl", default="openssl")
parser.add_argument("--screens", type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
channel = os.environ.get("TRACESQL_TEST_BROWSER", "chromium")
if channel not in {"msedge", "chromium"}:
    parser.error("TRACESQL_TEST_BROWSER must be chromium or msedge")
screens = args.screens or root / "evidence/t015-r"
screens.mkdir(exist_ok=True)
with TemporaryDirectory() as temp, socket.socket() as listener, ExitStack() as patches:
    directory = Path(temp)
    with ZipFile(args.wheel) as archive:
        archive.extractall(directory / "wheel")
    sys.path.insert(0, str(directory / "wheel"))
    from tracesql.static import analyze
    from tracesql.web import public_static
    from tracesql.web.app import create_app

    assert Path(public_static.__file__).is_relative_to(directory)
    sql = (root / "examples/static/parcel_scorecard.sql").read_text(encoding="utf-8")
    report = analyze(sql).to_json().encode()
    assert hashlib.sha256(report).hexdigest() == "ca433c2d1c271a2c39df1f682f95a51ee1d2eea7bce6e37aeb95f82230fba5e2"
    received = []

    def dispatch(command, payload, deadline, cancelled):
        job = json.loads(payload)
        received.append(job["sql"])
        if len(received) == 1:
            assert job == {"sql": "SELECT 1"}
            return b'{"status":"completed"}'
        assert job == {"sql": sql, "expected_grain": None}
        return report

    listener.bind(("127.0.0.1", 0))
    origin = f"https://127.0.0.1:{listener.getsockname()[1]}"
    # The handler resolves supervise when a request arrives, after factory startup.
    patches.enter_context(patch.object(public_static, "supervise", dispatch))
    patches.enter_context(patch.object(public_static, "sandbox_command", return_value=["fixture"]))
    patches.enter_context(patch.dict(os.environ, {
        "TRACESQL_WEB_MODE": "public-static",
        "TRACESQL_PUBLIC_ORIGIN": origin,
        "TRACESQL_FEEDBACK_DIR": "",
    }))
    application = create_app("public-static")
    cert, key = directory / "cert.pem", directory / "key.pem"
    subprocess.run([
        args.openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-subj", "/CN=localhost", "-keyout", key, "-out", cert,
    ], check=True, capture_output=True)
    server = uvicorn.Server(uvicorn.Config(
        application, ssl_certfile=str(cert), ssl_keyfile=str(key),
        access_log=False, proxy_headers=False, log_level="warning",
    ))
    thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        end = monotonic() + 8
        while not server.started and monotonic() < end:
            sleep(.05)
        assert server.started
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=channel if channel == "msedge" else None, headless=True)
            with browser.new_context(ignore_https_errors=True, viewport={"width":1440,"height":900}) as context:
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)
                page.on("request", lambda req: errors.append(req.url) if not req.url.startswith(origin + "/") else None)
                pending = []
                def hold_logo(route):
                    pending.append(route)
                page.route("**/brand/logo-mark.svg", hold_logo)
                with page.expect_request("**/brand/logo-mark.svg"):
                    page.goto(origin+"/static-xray", wait_until="commit")
                brand = page.get_by_role("link",name="TraceSQL",exact=True)
                expect(brand).to_be_visible()
                assert not brand.locator("img").evaluate("i=>i.complete && i.naturalWidth>0")
                pending[0].continue_()
                assert brand.locator("img").evaluate("async i=>{await i.decode();return i.naturalWidth>0}")
                page.unroute("**/brand/logo-mark.svg", hold_logo)
                print("Logo visible link before image readiness, then decoded successfully.")
                for path in ("/", "/static-xray", "/data-debugger", "/documentation", "/examples"):
                    assert page.goto(origin+path).ok
                    expect(page.get_by_text("Public static mode",exact=True)).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.locator('main a[href$="?example=parcel-scorecard"]').press("Enter")
                with page.expect_response(lambda r:r.url.endswith("/api/static-xray/analyze")) as reply:
                    page.get_by_role("button",name="Analyze SQL").click()
                assert reply.value.status == 200
                assert reply.value.body() == report
                with page.expect_download() as download:
                    page.get_by_role("button",name="Export JSON").click()
                assert download.value.path().read_bytes() == report
                page.screenshot(path=screens/"public-static-parcel-1440x900.png",animations="disabled")
                page.locator("#expected-grain").fill("region")
                expect(page.get_by_text("Stale report",exact=True)).to_be_visible()
                expect(page.locator("[data-export]")).to_be_disabled()
                page.goto(origin+"/data-debugger?example=enterprise")
                page.get_by_role("button",name="View Results",exact=True).click()
                expect(page.get_by_role("region",name="Investigation Results")).to_be_visible()
                assert not page.locator('input[type=file], [data-run]').count()
                page.screenshot(path=screens/"public-static-debugger-1440x900.png",animations="disabled")
                for action in ("discover","inspect","validate","run"):
                    assert context.request.post(origin+"/api/data-debugger/"+action,data={"sql":"SELECT 1"}).status == 404
                assert not errors, errors
                assert received == ["SELECT 1",sql]
                print("Fresh wheel HTTPS loopback, all five pages, parcel dispatch/export, stale state, stored enterprise results, four absent debugger routes: passed.", channel, browser.version)
            browser.close()
    finally:
        server.should_exit = True
        thread.join(8)
        assert not thread.is_alive()
