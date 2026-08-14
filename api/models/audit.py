"""Audit trail for administrative actions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base
from api.models.enums import AuditResult
from api.utils import utcnow

_audit_result = Enum(
    AuditResult, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e]
)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str | None] = mapped_column(String(255), default=None)
    result: Mapped[AuditResult] = mapped_column(_audit_result, default=AuditResult.SUCCESS)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    ip_address: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
