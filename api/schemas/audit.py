"""Audit log schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from api.models.enums import AuditResult
from api.utils import UTCDateTime


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    action: str
    target: str | None = None
    result: AuditResult
    details: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: UTCDateTime
