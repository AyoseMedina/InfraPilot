"""InfraPilot API application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.config import Settings, get_settings
from api.database import get_session_factory, init_db
from api.middleware import RateLimitMiddleware, RequestLogMiddleware
from api.routes import api_router, health
from api.services import user_service
from api.services.scheduler import BackgroundScheduler

logger = logging.getLogger("infrapilot")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

DESCRIPTION = """
InfraPilot is a lightweight infrastructure monitoring and IT automation platform.

* **Agents** report CPU, memory, disk, uptime and service state.
* **The alert engine** raises and resolves alerts from configurable thresholds.
* **Automation** only ever runs tasks from a server-side whitelist — never an
  arbitrary shell command.
* **JWT authentication** with `admin` / `operator` / `viewer` roles protects
  every endpoint, and administrative actions land in the audit log.
"""


def configure_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=logging.DEBUG if settings.debug else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        with get_session_factory()() as session:
            created = user_service.bootstrap_admin(session)
            if created is not None:
                logger.warning(
                    "Created default administrator '%s'. Change its password immediately.",
                    created.username,
                )

        scheduler: BackgroundScheduler | None = None
        if settings.scheduler_enabled and not settings.testing:
            scheduler = BackgroundScheduler(settings.scheduler_interval_seconds)
            scheduler.start()
        app.state.scheduler = scheduler
        try:
            yield
        finally:
            if scheduler is not None:
                await scheduler.stop()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings

    app.add_middleware(RequestLogMiddleware)
    if settings.rate_limit_enabled and not settings.testing:
        app.add_middleware(
            RateLimitMiddleware,
            max_requests=settings.rate_limit_requests,
            window_seconds=settings.rate_limit_window_seconds,
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(api_router, prefix=settings.api_prefix)

    if FRONTEND_DIR.is_dir():
        app.mount(
            "/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static"
        )

        @app.get("/", include_in_schema=False, response_model=None)
        def dashboard_index() -> FileResponse | JSONResponse:
            index = FRONTEND_DIR / "index.html"
            if index.is_file():
                return FileResponse(index)
            return JSONResponse({"detail": "Dashboard not built"}, status_code=404)

    else:  # pragma: no cover - only when the frontend folder is absent

        @app.get("/", include_in_schema=False)
        def root() -> dict[str, str]:
            return {"app": settings.app_name, "docs": "/docs"}

    return app


app = create_app()
