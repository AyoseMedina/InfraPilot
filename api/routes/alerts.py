"""Alert endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select

from api.config import get_settings
from api.deps import DbSession, PageParams, RequireOperator, RequireViewer, client_ip
from api.models import Alert, AlertStatus, AlertType, Server
from api.schemas.alert import AlertRead, AlertThresholds, AlertWithServer
from api.schemas.common import Page
from api.services import audit_service
from api.utils import utcnow

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=Page[AlertWithServer], summary="List alerts")
def list_alerts(
    viewer: RequireViewer,
    db: DbSession,
    page: PageParams,
    server_id: int | None = None,
    alert_status: AlertStatus | None = None,
    alert_type: AlertType | None = None,
) -> Page[AlertWithServer]:
    stmt = select(Alert, Server.hostname).join(Server, Server.id == Alert.server_id)
    if server_id is not None:
        stmt = stmt.where(Alert.server_id == server_id)
    if alert_status is not None:
        stmt = stmt.where(Alert.status == alert_status)
    if alert_type is not None:
        stmt = stmt.where(Alert.alert_type == alert_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(Alert.created_at.desc(), Alert.id.desc())
    rows = db.execute(ordered.limit(page.limit).offset(page.offset)).all()

    items = [
        AlertWithServer(**AlertRead.model_validate(alert).model_dump(), hostname=hostname)
        for alert, hostname in rows
    ]
    return Page[AlertWithServer](
        items=items, total=int(total), limit=page.limit, offset=page.offset
    )


@router.get("/thresholds", response_model=AlertThresholds, summary="Configured thresholds")
def thresholds(viewer: RequireViewer) -> AlertThresholds:
    settings = get_settings()
    return AlertThresholds(
        cpu_threshold=settings.cpu_threshold,
        cpu_sustained_minutes=settings.cpu_sustained_minutes,
        memory_threshold=settings.memory_threshold,
        disk_threshold=settings.disk_threshold,
        offline_after_seconds=settings.offline_after_seconds,
    )


@router.get("/{alert_id}", response_model=AlertRead, summary="Get an alert")
def get_alert(alert_id: int, viewer: RequireViewer, db: DbSession) -> AlertRead:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return AlertRead.model_validate(alert)


@router.post(
    "/{alert_id}/resolve", response_model=AlertRead, summary="Manually resolve an alert"
)
def resolve_alert(
    alert_id: int, request: Request, operator: RequireOperator, db: DbSession
) -> AlertRead:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    if alert.status == AlertStatus.RESOLVED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Alert is already resolved"
        )

    now = utcnow()
    alert.status = AlertStatus.RESOLVED
    alert.resolved_at = now
    alert.updated_at = now
    db.commit()
    db.refresh(alert)

    audit_service.record(
        db,
        username=operator.username,
        action="resolve_alert",
        target=str(alert_id),
        details={"alert_type": alert.alert_type.value},
        ip_address=client_ip(request),
    )
    return AlertRead.model_validate(alert)
