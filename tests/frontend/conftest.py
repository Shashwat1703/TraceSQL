import os
import socket
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from tracesql.web.app import create_app

pytest_plugins = ("pytester",)


@pytest.fixture(scope="session")
def browser():
    browser_name = os.environ.get("TRACESQL_TEST_BROWSER", "chromium").lower()
    if browser_name not in {"chromium", "msedge"}:
        raise ValueError("TRACESQL_TEST_BROWSER must be chromium or msedge")
    channel = "msedge" if browser_name == "msedge" else None
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(channel=channel, headless=True)
        print(f"Browser: {channel or 'Playwright-managed Chromium'} {chromium.version}")
        yield chromium
        chromium.close()


@pytest.fixture(scope="session")
def servers():
    workers = []
    origins = {}
    try:
        for mode in ("local", "public-demo"):
            listener = socket.socket()
            requested_port = int(os.environ.get("TRACESQL_TEST_LOCAL_PORT", "0")) if mode == "local" else 0
            listener.bind(("127.0.0.1", requested_port))
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(create_app(mode), log_level="warning", lifespan="off"))
            thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            workers.append((server, thread, listener))
            thread.start()
            deadline = monotonic() + 5
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.02)
            assert server.started, f"{mode} preview server did not start"
            origins[mode] = f"http://127.0.0.1:{port}"
        yield origins
    finally:
        for server, thread, listener in workers:
            server.should_exit = True
            thread.join(timeout=5)
            listener.close()
