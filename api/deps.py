"""Shared FastAPI dependencies: authentication, RBAC and pagination."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.database import get_db
from api.models import ROLE_RANK, AgentToken, Role, Server, User
from api.security import TokenError, decode_token, hash_agent_token
from api.services import user_service
from api.utils import utcnow

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")

DbSession = Annotated[Session, Depends(get_db)]


def client_ip(request: Request) -> str | None:
    """Best-effort client IP, honouring a single reverse proxy hop."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Resolve the authenticated user from the ``Authorization`` header."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    username = payload.get("sub")
    user = user_service.get_by_username(db, username) if username else None
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or unknown"
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(minimum: Role):
    """Dependency factory enforcing a minimum role."""

    def _dependency(user: CurrentUser) -> User:
        if ROLE_RANK[user.role] < ROLE_RANK[minimum]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action requires the '{minimum.value}' role",
            )
        return user

    return _dependency


RequireViewer = Annotated[User, Depends(require_role(Role.VIEWER))]
RequireOperator = Annotated[User, Depends(require_role(Role.OPERATOR))]
RequireAdmin = Annotated[User, Depends(require_role(Role.ADMIN))]


def get_current_agent_server(
    db: DbSession,
    x_agent_token: Annotated[str | None, Header(alias="X-Agent-Token")] = None,
) -> Server:
    """Authenticate an agent from its ``X-Agent-Token`` header."""
    if not x_agent_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing agent token"
        )

    stmt = select(AgentToken).where(AgentToken.token_hash == hash_agent_token(x_agent_token))
    token = db.execute(stmt).scalars().first()
    if token is None or not token.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent token"
        )

    server = db.get(Server, token.server_id)
    if server is None or not server.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Server is disabled"
        )

    token.last_used_at = utcnow()
    db.commit()
    return server


AgentServer = Annotated[Server, Depends(get_current_agent_server)]


@dataclass(frozen=True)
class Pagination:
    """Reusable ``limit``/``offset`` query parameters."""

    limit: int = 50
    offset: int = 0


def pagination_params(
    limit: int = Query(default=50, ge=1, le=500, description="Maximum items to return"),
    offset: int = Query(default=0, ge=0, description="Items to skip"),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


PageParams = Annotated[Pagination, Depends(pagination_params)]


def get_server_or_404(db: Session, server_id: int) -> Server:
    server = db.get(Server, server_id)
    if server is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Server {server_id} not found"
        )
    return server
