"""Loopback preview for the shared TraceSQL workbenches."""

import argparse
import json
import os
from hashlib import sha256
from secrets import token_urlsafe
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .reports import adapt_report, label, state
from .feedback import CATEGORIES, COMMENT_LIMIT, EMAIL_LIMIT
from .feedback_api import submission_endpoint
from .public_limits import PublicRequestLimit, missing_route
from .debugger_examples import DIRECTORY as DEBUGGER_FIXTURES, EXAMPLES as DEBUGGER_EXAMPLES, read_example
from .library import DEBUGGER_LESSONS, LIVE_STATIC, STORED_STATIC

HERE = Path(__file__).resolve().parent
GITHUB = "https://github.com/Shashwat1703/TraceSQL"
NAVIGATION = (
    ("static_xray", "SQL Static Analysis"), ("debugger", "Data Debugger"),
    ("examples", "Examples"), ("documentation", "Documentation"),
)
FIXTURES = {
    "completed": ("Projection star", "Inspect how a wildcard projection depends on the input schema."),
    "incomplete": ("Unresolved template input", "See how an opaque source limits coverage while a literal NULL comparison remains assessable."),
    "rejected": ("Statement budget", "Inspect a structured rejection when a script exceeds the supported statement count."),
}
SIMPLE_SQL = """SELECT
    c.territory,
    SUM(s.amount) AS total_sales
FROM demo.sales AS s
LEFT JOIN demo.customers AS c
    ON s.customer_id = c.customer_id
WHERE c.status = 'Active'
GROUP BY c.territory;
"""


def read_fixture(slug):
    packaged = HERE / "fixtures"
    directory = packaged if packaged.is_dir() else HERE.parents[2] / "examples/static/reports"
    return adapt_report(json.loads((directory / f"{slug}.json").read_text(encoding="utf-8")))


def create_app(mode=None):
    if mode is None:
        mode = os.environ.get("TRACESQL_WEB_MODE", "local")
        if mode == "public-static":
            raise ValueError("Public live analysis is held pending Linux containment review.")
    if mode not in {"local", "public-demo", "public-static"}:
        raise ValueError("TRACESQL_WEB_MODE must be local, public-demo or public-static")
    live_static = mode in {"local", "public-static"}

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.post("/api/feedback", name="submit_feedback")(submission_endpoint())
    assets = HERE / "static"
    fingerprint = sha256()
    for path in sorted(assets.rglob("*")):
        if path.is_file():
            fingerprint.update(path.relative_to(assets).as_posix().encode() + b"\0")
            fingerprint.update(sha256(path.read_bytes()).digest())
    app.mount(f"/assets/{fingerprint.hexdigest()[:16]}", StaticFiles(directory=assets), name="assets")
    app.mount("/assets", StaticFiles(directory=assets), name="legacy_assets")
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters["label"] = label
    templates.env.globals["state"] = state

    @app.middleware("http")
    async def response_headers(request, call_next):
        response = await call_next(request)
        nonce = getattr(request.state, "editor_nonce", None)
        style = f"; style-src 'self' 'nonce-{nonce}'" if nonce else ""
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'" + style
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/assets/") or response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    def render(request, template, page, title, **context):
        return templates.TemplateResponse(request, template, {
            "page": page, "title": title, "mode": mode, "navigation": NAVIGATION,
            "github": GITHUB, "fixtures": FIXTURES, **context,
            "feedback_categories": CATEGORIES, "feedback_comment_limit": COMMENT_LIMIT,
            "feedback_email_limit": EMAIL_LIMIT,
        })

    @app.get("/")
    async def landing(request: Request):
        return render(request, "landing.html", "landing", "SQL investigation workbench")

    @app.get("/static-xray")
    async def static_xray(request: Request, fixture: str | None = None, example: str | None = None):
        if fixture is not None and fixture not in FIXTURES:
            raise HTTPException(404, "Unknown fixture preview")
        if example is not None and (not live_static or example not in LIVE_STATIC or fixture is not None):
            raise HTTPException(404, "Live SQL example unavailable")
        if live_static and fixture is None:
            request.state.editor_nonce = token_urlsafe(24)
            return render(request, "static_live.html", "static_xray", "SQL Static Analysis",
                          editor_nonce=request.state.editor_nonce, live_examples=LIVE_STATIC, example=example)
        return render(request, "workbench.html", "static_xray", "SQL Static Analysis",
                      fixture=fixture, report=read_fixture(fixture) if fixture else None)

    @app.get("/static-xray/examples/{slug}", response_class=PlainTextResponse)
    def static_example(slug: str):
        if slug == "simple":
            return SIMPLE_SQL
        if slug != "parcel-scorecard":
            raise HTTPException(404, "Unknown SQL example")
        directory = HERE / "examples"
        if not directory.is_dir():
            directory = HERE.parents[2] / "examples/static"
        return (directory / "parcel_scorecard.sql").read_text(encoding="utf-8")

    if mode == "local":
        from .debugger_api import CSV_LIMITS, PLANNER_LIMITS, discover_request, inspect_request, run_request, validate_request
        from .static_api import analyze_request

        app.post("/api/static-xray/analyze")(analyze_request)
        app.post("/api/data-debugger/discover")(discover_request)
        app.post("/api/data-debugger/inspect")(inspect_request)
        app.post("/api/data-debugger/validate")(validate_request)
        app.post("/api/data-debugger/run")(run_request)
    elif mode == "public-static":
        from .public_static import endpoint

        app.post("/api/static-xray/analyze")(endpoint(os.environ.get("TRACESQL_PUBLIC_ORIGIN")))

    @app.get("/data-debugger")
    async def debugger(request: Request, example: str | None = None):
        if example is not None and example not in DEBUGGER_EXAMPLES:
            raise HTTPException(404, "Unknown debugger example")
        request.state.editor_nonce = token_urlsafe(24)
        return render(request, "debugger.html", "debugger", "Data Debugger",
                      editor_nonce=request.state.editor_nonce, example=example,
                      debugger_examples=DEBUGGER_EXAMPLES, csv=CSV_LIMITS if mode == "local" else None,
                      planner=PLANNER_LIMITS if mode == "local" else None)

    @app.get("/data-debugger/examples/{slug}")
    def debugger_example(slug: str):
        if slug not in DEBUGGER_EXAMPLES:
            raise HTTPException(404, "Unknown debugger example")
        if mode != "local":
            return Response((DEBUGGER_FIXTURES / f"{slug}.preview.json").read_bytes(), media_type="application/json")
        from .debugger_api import inspect_uploads

        example = read_example(slug)
        example["title"] = DEBUGGER_EXAMPLES[slug][0]
        example["preview"] = inspect_uploads({"files": example["files"]})["files"]
        return example

    @app.get("/data-debugger/examples/{slug}/report")
    def debugger_example_report(slug: str):
        if slug not in DEBUGGER_EXAMPLES:
            raise HTTPException(404, "Unknown debugger example")
        return Response((DEBUGGER_FIXTURES / f"{slug}.json").read_bytes(), media_type="application/json")

    @app.get("/examples")
    async def examples(request: Request):
        return render(request, "examples.html", "examples", "Example Library",
                      reports={slug: read_fixture(slug) for slug in FIXTURES}, debugger_examples=DEBUGGER_EXAMPLES,
                      live_examples=LIVE_STATIC, stored_lessons=STORED_STATIC, debugger_lessons=DEBUGGER_LESSONS)

    @app.get("/documentation")
    async def documentation(request: Request):
        return render(request, "documentation.html", "documentation", "Documentation")

    if mode != "local":
        app.add_exception_handler(404, missing_route)
        app.add_middleware(PublicRequestLimit)
    return app


def create_public_app():
    mode = os.environ.get("TRACESQL_WEB_MODE", "public-demo")
    if mode == "public-static":
        raise ValueError("Public live analysis is held pending Linux containment review.")
    if mode != "public-demo":
        raise ValueError("The public server requires a public web mode.")
    return create_app(mode)


def main():
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, proxy_headers=False)
