"""Server inventory endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status

from api.deps import (
    DbSession,
    PageParams,
    RequireAdmin,
    RequireViewer,
    client_ip,
    get_server_or_404,
)
from api.models import AgentToken
from api.schemas.common import Page
from api.schemas.metric import MetricRead, MetricStats
from api.schemas.server import (
    AgentTokenCreate,
    AgentTokenCreated,
    AgentTokenRead,
    ServerCreate,
    ServerRead,
    ServerSummary,
    ServerUpdate,
)
from api.schemas.service import ServiceStatusRead
from api.services import audit_service, metric_service, server_service
from api.services.server_service import ServerAlreadyExists

router = APIRouter(prefix="/servers", tags=["servers"])


@router.get("", response_model=Page[ServerSummary], summary="List servers")
def list_servers(
    viewer: RequireViewer,
    db: DbSession,
    page: PageParams,
    environment: Annotated[str | None, Query(max_length=32)] = None,
    active_only: bool = False,
) -> Page[ServerSummary]:
    servers, total = server_service.list_servers(
        db,
        environment=environment,
        active_only=active_only,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[ServerSummary](
        items=server_service.build_summaries(db, servers),
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "",
    response_model=ServerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a server (admin only)",
)
def create_server(
    payload: ServerCreate, request: Request, admin: RequireAdmin, db: DbSession
) -> ServerRead:
    try:
        server = server_service.create_server(db, payload.model_dump())
    except ServerAlreadyExists as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    audit_service.record(
        db,
        username=admin.username,
        action="create_server",
        target=server.hostname,
        ip_address=client_ip(request),
    )
    return ServerRead.model_validate(server)


@router.get("/{server_id}", response_model=ServerSummary, summary="Get a server")
def get_server(server_id: int, viewer: RequireViewer, db: DbSession) -> ServerSummary:
    server = get_server_or_404(db, server_id)
    return server_service.build_summaries(db, [server])[0]


@router.patch("/{server_id}", response_model=ServerRead, summary="Update a server (admin only)")
def update_server(
    server_id: int,
    payload: ServerUpdate,
    request: Request,
    admin: RequireAdmin,
    db: DbSession,
) -> ServerRead:
    server = get_server_or_404(db, server_id)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(server, field, value)
    db.commit()
    db.refresh(server)

    audit_service.record(
        db,
        username=admin.username,
        action="update_server",
        target=server.hostname,
        details={key: str(value) for key, value in data.items()},
        ip_address=client_ip(request),
    )
    return ServerRead.model_validate(server)


@router.delete(
    "/{server_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a server (admin only)",
)
def delete_server(
    server_id: int, request: Request, admin: RequireAdmin, db: DbSession
) -> None:
    server = get_server_or_404(db, server_id)
    hostname = server.hostname
    db.delete(server)
    db.commit()
    audit_service.record(
        db,
        username=admin.username,
        action="delete_server",
        target=hostname,
        ip_address=client_ip(request),
    )


# ---------------------------------------------------------------------------
# Nested resources
# ---------------------------------------------------------------------------
@router.get(
    "/{server_id}/metrics", response_model=Page[MetricRead], summary="Metric history"
)
def server_metrics(
    server_id: int,
    viewer: RequireViewer,
    db: DbSession,
    page: PageParams,
    since_minutes: Annotated[int | None, Query(ge=1, le=43200)] = None,
) -> Page[MetricRead]:
    get_server_or_404(db, server_id)
    metrics, total = metric_service.list_metrics(
        db,
        server_id,
        since_minutes=since_minutes,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[MetricRead](
        items=[MetricRead.model_validate(metric) for metric in metrics],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/{server_id}/metrics/stats",
    response_model=MetricStats,
    summary="Aggregated metrics over a window",
)
def server_metric_stats(
    server_id: int,
    viewer: RequireViewer,
    db: DbSession,
    window_minutes: Annotated[int, Query(ge=1, le=43200)] = 60,
) -> MetricStats:
    get_server_or_404(db, server_id)
    return metric_service.metric_stats(db, server_id, window_minutes)


@router.get(
    "/{server_id}/services",
    response_model=list[ServiceStatusRead],
    summary="Current service states",
)
def server_services(
    server_id: int, viewer: RequireViewer, db: DbSession
) -> list[ServiceStatusRead]:
    server = get_server_or_404(db, server_id)
    return [
        ServiceStatusRead.model_validate(service)
        for service in sorted(server.services, key=lambda item: item.name)
    ]


@router.get(
    "/{server_id}/tokens",
    response_model=list[AgentTokenRead],
    summary="List agent tokens (admin only)",
)
def list_tokens(server_id: int, admin: RequireAdmin, db: DbSession) -> list[AgentTokenRead]:
    server = get_server_or_404(db, server_id)
    return [AgentTokenRead.model_validate(token) for token in server.agent_tokens]


@router.post(
    "/{server_id}/tokens",
    response_model=AgentTokenCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Issue an agent token (admin only)",
)
def create_token(
    server_id: int,
    payload: AgentTokenCreate,
    request: Request,
    admin: RequireAdmin,
    db: DbSession,
) -> AgentTokenCreated:
    server = get_server_or_404(db, server_id)
    token, plaintext = server_service.issue_agent_token(db, server, payload.name)
    audit_service.record(
        db,
        username=admin.username,
        action="create_agent_token",
        target=server.hostname,
        details={"token_name": token.name, "prefix": token.token_prefix},
        ip_address=client_ip(request),
    )
    return AgentTokenCreated(
        **AgentTokenRead.model_validate(token).model_dump(), token=plaintext
    )


@router.delete(
    "/{server_id}/tokens/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Revoke an agent token (admin only)",
)
def revoke_token(
    server_id: int,
    token_id: int,
    request: Request,
    admin: RequireAdmin,
    db: DbSession,
) -> None:
    server = get_server_or_404(db, server_id)
    token = db.get(AgentToken, token_id)
    if token is None or token.server_id != server.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Token not found")

    token.is_active = False
    db.commit()
    audit_service.record(
        db,
        username=admin.username,
        action="revoke_agent_token",
        target=server.hostname,
        details={"token_id": token_id, "prefix": token.token_prefix},
        ip_address=client_ip(request),
    )
