"""Loopback preview for the shared TraceSQL workbenches."""

import argparse
import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .reports import adapt_report, label, state

HERE = Path(__file__).resolve().parent
GITHUB = "https://github.com/Shashwat1703/TraceSQL"
NAVIGATION = (
    ("static_xray", "Static X-Ray"), ("debugger", "Data Debugger"),
    ("examples", "Examples"), ("documentation", "Documentation"),
)
FIXTURES = {
    "completed": ("Projection star", "Inspect how a wildcard projection depends on the input schema."),
    "incomplete": ("Unresolved template input", "See how an opaque source limits coverage while a literal NULL comparison remains assessable."),
    "rejected": ("Statement budget", "Inspect a structured rejection when a script exceeds the supported statement count."),
}


def read_fixture(slug):
    packaged = HERE / "fixtures"
    directory = packaged if packaged.is_dir() else HERE.parents[2] / "examples/static/reports"
    return adapt_report(json.loads((directory / f"{slug}.json").read_text(encoding="utf-8")))


def create_app(mode=None):
    if mode is None:
        mode = os.environ.get("TRACESQL_WEB_MODE", "local")
    if mode not in {"local", "public-demo"}:
        raise ValueError("TRACESQL_WEB_MODE must be local or public-demo")

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.mount("/assets", StaticFiles(directory=HERE / "static"), name="assets")
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters["label"] = label
    templates.env.globals["state"] = state

    @app.middleware("http")
    async def response_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def render(request, template, page, title, **context):
        return templates.TemplateResponse(request, template, {
            "page": page, "title": title, "mode": mode, "navigation": NAVIGATION,
            "github": GITHUB, "fixtures": FIXTURES, **context,
        })

    @app.get("/")
    async def landing(request: Request):
        return render(request, "landing.html", "landing", "SQL investigation workbench",
                      sample=read_fixture("completed"))

    @app.get("/static-xray")
    async def static_xray(request: Request, fixture: str | None = None):
        if fixture is not None and fixture not in FIXTURES:
            raise HTTPException(404, "Unknown fixture preview")
        return render(request, "workbench.html", "static_xray", "Static X-Ray",
                      fixture=fixture, report=read_fixture(fixture) if fixture else None)

    @app.get("/data-debugger")
    async def debugger(request: Request):
        return render(request, "workbench.html", "debugger", "Data Debugger",
                      fixture=None, report=None)

    @app.get("/examples")
    async def examples(request: Request):
        return render(request, "examples.html", "examples", "Example Library",
                      reports={slug: read_fixture(slug) for slug in FIXTURES})

    @app.get("/documentation")
    async def documentation(request: Request):
        return render(request, "documentation.html", "documentation", "Documentation")

    return app


def main():
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
