"""Audit trail helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import AuditLog, AuditResult


def record(
    db: Session,
    *,
    username: str,
    action: str,
    target: str | None = None,
    result: AuditResult = AuditResult.SUCCESS,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Append an entry to the audit log."""
    entry = AuditLog(
        username=username,
        action=action,
        target=target,
        result=result,
        details=details,
        ip_address=ip_address,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry


def list_logs(
    db: Session,
    *,
    username: str | None = None,
    action: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    """Return a page of audit entries, newest first, plus the total count."""
    stmt = select(AuditLog)
    if username:
        stmt = stmt.where(AuditLog.username == username)
    if action:
        stmt = stmt.where(AuditLog.action == action)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    rows = db.execute(ordered.limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)
