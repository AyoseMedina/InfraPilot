"""Aggregated dashboard endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from api.deps import DbSession, RequireAdmin, RequireViewer
from api.models import Alert, AlertStatus, Server
from api.schemas.alert import AlertRead, AlertWithServer
from api.schemas.dashboard import DashboardOverview, InfrastructureCounters
from api.services import server_service
from api.services.scheduler import run_maintenance_cycle

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "/overview", response_model=DashboardOverview, summary="Infrastructure overview"
)
def overview(
    viewer: RequireViewer,
    db: DbSession,
    recent_alerts: Annotated[int, Query(ge=0, le=100)] = 10,
) -> DashboardOverview:
    servers = db.execute(select(Server).order_by(Server.hostname)).scalars().all()
    summaries = server_service.build_summaries(db, list(servers))
    counters = server_service.infrastructure_counters(db, summaries)

    alert_rows = (
        db.execute(
            select(Alert, Server.hostname)
            .join(Server, Server.id == Alert.server_id)
            .where(Alert.status == AlertStatus.ACTIVE)
            .order_by(Alert.created_at.desc(), Alert.id.desc())
            .limit(recent_alerts)
        ).all()
        if recent_alerts
        else []
    )

    return DashboardOverview(
        counters=InfrastructureCounters(**counters),
        servers=summaries,
        recent_alerts=[
            AlertWithServer(**AlertRead.model_validate(alert).model_dump(), hostname=hostname)
            for alert, hostname in alert_rows
        ],
    )


@router.post(
    "/maintenance",
    summary="Run one maintenance cycle now (admin only)",
    description=(
        "Runs offline detection, HTTP/TCP checks, stale-job expiry and metric "
        "retention immediately instead of waiting for the background scheduler."
    ),
)
def run_maintenance(admin: RequireAdmin, db: DbSession) -> dict[str, int]:
    return run_maintenance_cycle(db)
