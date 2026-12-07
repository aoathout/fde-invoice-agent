"""Invoice intake API: health, sample seeding, and the review routes."""

import html

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from invoice_agent import __version__
from invoice_agent.api import CORS_ORIGINS, lifespan_for, register_routes
from invoice_agent.config import Settings
from invoice_agent.constants import HEALTH_PATH, SERVICE_NAME, SERVICE_TITLE
from invoice_agent.logging import RequestContextMiddleware, configure_logging


class HealthResponse(BaseModel):
    """Liveness payload. It does not claim the intake workflow is ready."""

    status: str
    service: str
    version: str
    environment: str
    llm_provider: str


def render_home(settings: Settings) -> str:
    """A short status page so a browser shows what this process is."""

    title = html.escape(SERVICE_TITLE)
    environment = html.escape(settings.app_env)
    provider = html.escape(settings.llm_provider.value)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    body {{
      margin: 0;
      background: #fafaf9;
      color: #1c1917;
      font-family: "Segoe UI", sans-serif;
    }}
    main {{ max-width: 40rem; margin: 0 auto; padding: 4rem 1.5rem; }}
    h1 {{ font-family: Georgia, serif; font-weight: 500; }}
    a {{ color: #1d4ed8; }}
  </style>
</head>
<body>
  <main>
    <p>Forward-deployed portfolio · Project 3</p>
    <h1>{title}</h1>
    <p>
      Status: MVP. This API extracts sample invoices, validates them, and posts
      the clean ones. The review queue is the Next.js app on port 3000.
    </p>
    <ul>
      <li>Environment: {environment}</li>
      <li>Model access: {provider}</li>
      <li><a href="{HEALTH_PATH}">Health check</a></li>
      <li><a href="/api/invoices">Invoice queue JSON</a></li>
      <li><a href="/api/export/quickbooks">QuickBooks-style export</a></li>
    </ul>
    <p>The plan lives in <code>docs/PLAN.md</code>.</p>
  </main>
</body>
</html>
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the ASGI app. Tests pass their own settings."""

    resolved = settings if settings is not None else Settings()
    configure_logging(resolved.log_level)
    app = FastAPI(
        title=SERVICE_TITLE,
        version=__version__,
        summary="Extract invoices, validate them in code, and queue the exceptions.",
        lifespan=lifespan_for(resolved),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(CORS_ORIGINS),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_routes(app, resolved)

    @app.get(HEALTH_PATH, response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=SERVICE_NAME,
            version=__version__,
            environment=resolved.app_env,
            llm_provider=resolved.llm_provider.value,
        )

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        return HTMLResponse(render_home(resolved))

    return app


app = create_app()


def main() -> None:
    """Run the API from the `invoice-agent` console script."""

    settings = Settings()
    configure_logging(settings.log_level)
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
