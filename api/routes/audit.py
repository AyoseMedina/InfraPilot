"""Audit log endpoints (administrators only)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from api.deps import DbSession, PageParams, RequireAdmin
from api.schemas.audit import AuditLogRead
from api.schemas.common import Page
from api.services import audit_service

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=Page[AuditLogRead], summary="List audit entries")
def list_audit_logs(
    admin: RequireAdmin,
    db: DbSession,
    page: PageParams,
    username: Annotated[str | None, Query(max_length=64)] = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
) -> Page[AuditLogRead]:
    logs, total = audit_service.list_logs(
        db, username=username, action=action, limit=page.limit, offset=page.offset
    )
    return Page[AuditLogRead](
        items=[AuditLogRead.model_validate(entry) for entry in logs],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
