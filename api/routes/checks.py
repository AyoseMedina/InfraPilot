"""HTTP / TCP endpoint check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from api.deps import (
    DbSession,
    RequireAdmin,
    RequireOperator,
    RequireViewer,
    client_ip,
    get_server_or_404,
)
from api.models import CheckType, EndpointCheck
from api.schemas.service import (
    CheckRunResult,
    EndpointCheckCreate,
    EndpointCheckRead,
    EndpointCheckUpdate,
)
from api.services import audit_service, check_service

router = APIRouter(tags=["checks"])


def _get_check_or_404(db: DbSession, check_id: int) -> EndpointCheck:
    check = db.get(EndpointCheck, check_id)
    if check is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Check not found")
    return check


@router.get(
    "/checks", response_model=list[EndpointCheckRead], summary="List endpoint checks"
)
def list_checks(
    viewer: RequireViewer, db: DbSession, server_id: int | None = None
) -> list[EndpointCheckRead]:
    stmt = select(EndpointCheck)
    if server_id is not None:
        stmt = stmt.where(EndpointCheck.server_id == server_id)
    rows = db.execute(stmt.order_by(EndpointCheck.id)).scalars().all()
    return [EndpointCheckRead.model_validate(check) for check in rows]


@router.post(
    "/servers/{server_id}/checks",
    response_model=EndpointCheckRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an endpoint check (admin only)",
)
def create_check(
    server_id: int,
    payload: EndpointCheckCreate,
    request: Request,
    admin: RequireAdmin,
    db: DbSession,
) -> EndpointCheckRead:
    server = get_server_or_404(db, server_id)
    if payload.check_type == CheckType.TCP and not payload.port:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="TCP checks require a port",
        )

    duplicate = db.execute(
        select(EndpointCheck).where(
            EndpointCheck.server_id == server.id, EndpointCheck.name == payload.name
        )
    ).scalars().first()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A check named '{payload.name}' already exists for this server",
        )

    check = EndpointCheck(server_id=server.id, **payload.model_dump())
    db.add(check)
    db.commit()
    db.refresh(check)

    audit_service.record(
        db,
        username=admin.username,
        action="create_check",
        target=server.hostname,
        details={"name": check.name, "type": check.check_type.value, "target": check.target},
        ip_address=client_ip(request),
    )
    return EndpointCheckRead.model_validate(check)


@router.patch(
    "/checks/{check_id}",
    response_model=EndpointCheckRead,
    summary="Update a check (admin only)",
)
def update_check(
    check_id: int, payload: EndpointCheckUpdate, admin: RequireAdmin, db: DbSession
) -> EndpointCheckRead:
    check = _get_check_or_404(db, check_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(check, field, value)
    db.commit()
    db.refresh(check)
    return EndpointCheckRead.model_validate(check)


@router.delete(
    "/checks/{check_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a check (admin only)",
)
def delete_check(check_id: int, admin: RequireAdmin, db: DbSession) -> None:
    check = _get_check_or_404(db, check_id)
    db.delete(check)
    db.commit()


@router.post(
    "/checks/{check_id}/run",
    response_model=CheckRunResult,
    summary="Run a check immediately",
)
def run_check(
    check_id: int, request: Request, operator: RequireOperator, db: DbSession
) -> CheckRunResult:
    check = _get_check_or_404(db, check_id)
    outcome, _ = check_service.run_and_store(db, check)
    db.commit()

    audit_service.record(
        db,
        username=operator.username,
        action="run_check",
        target=check.name,
        details={"is_up": outcome.is_up, "error": outcome.error},
        ip_address=client_ip(request),
    )
    return CheckRunResult(
        check_id=check.id,
        name=check.name,
        is_up=outcome.is_up,
        latency_ms=outcome.latency_ms,
        error=outcome.error,
    )
