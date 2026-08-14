"""Unauthenticated health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from api.config import get_settings
from api.deps import DbSession
from api.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness / readiness probe")
def health(db: DbSession) -> HealthResponse:
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
        status_value = "ok"
    except Exception as exc:  # pragma: no cover - only on a broken database
        database = f"error: {exc}"[:120]
        status_value = "degraded"

    return HealthResponse(
        status=status_value,
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=database,
    )
