"""Alert schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from api.models.enums import AlertSeverity, AlertStatus, AlertType
from api.utils import UTCDateTime


class AlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    alert_type: AlertType
    severity: AlertSeverity
    status: AlertStatus
    subject: str | None = None
    message: str
    value: float | None = None
    threshold: float | None = None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    resolved_at: UTCDateTime | None = None


class AlertWithServer(AlertRead):
    hostname: str


class AlertThresholds(BaseModel):
    cpu_threshold: float
    cpu_sustained_minutes: int
    memory_threshold: float
    disk_threshold: float
    offline_after_seconds: int
