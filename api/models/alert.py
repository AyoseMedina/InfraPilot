"""Alerts raised by the alert engine."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.models.enums import AlertSeverity, AlertStatus, AlertType
from api.models.server import Server
from api.utils import utcnow

_alert_type = Enum(
    AlertType, native_enum=False, length=32, values_callable=lambda e: [m.value for m in e]
)
_alert_severity = Enum(
    AlertSeverity,
    native_enum=False,
    length=16,
    values_callable=lambda e: [m.value for m in e],
)
_alert_status = Enum(
    AlertStatus, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e]
)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    alert_type: Mapped[AlertType] = mapped_column(_alert_type, index=True)
    severity: Mapped[AlertSeverity] = mapped_column(
        _alert_severity, default=AlertSeverity.WARNING
    )
    status: Mapped[AlertStatus] = mapped_column(
        _alert_status, default=AlertStatus.ACTIVE, index=True
    )
    #: Distinguishes alerts of the same type on one server (e.g. service name).
    subject: Mapped[str | None] = mapped_column(String(128), default=None, index=True)
    message: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Float, default=None)
    threshold: Mapped[float | None] = mapped_column(Float, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    server: Mapped[Server] = relationship(back_populates="alerts")
