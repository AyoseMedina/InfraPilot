"""Monitored services and remote availability checks."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.models.enums import CheckType, ServiceState
from api.models.server import Server
from api.utils import utcnow

_service_state = Enum(
    ServiceState,
    native_enum=False,
    length=16,
    values_callable=lambda e: [m.value for m in e],
)
_check_type = Enum(
    CheckType, native_enum=False, length=8, values_callable=lambda e: [m.value for m in e]
)


class ServiceStatus(Base):
    """Current state of one service on one server (upserted on each report)."""

    __tablename__ = "service_statuses"
    __table_args__ = (UniqueConstraint("server_id", "name", name="uq_service_server_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    state: Mapped[ServiceState] = mapped_column(_service_state, default=ServiceState.UNKNOWN)
    detail: Mapped[str | None] = mapped_column(String(255), default=None)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    server: Mapped[Server] = relationship(back_populates="services")


class EndpointCheck(Base):
    """An HTTP or TCP check attached to a server."""

    __tablename__ = "endpoint_checks"
    __table_args__ = (UniqueConstraint("server_id", "name", name="uq_check_server_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    check_type: Mapped[CheckType] = mapped_column(_check_type, default=CheckType.HTTP)
    target: Mapped[str] = mapped_column(String(512))
    port: Mapped[int | None] = mapped_column(Integer, default=None)
    expected_status: Mapped[int] = mapped_column(Integer, default=200)
    timeout_seconds: Mapped[float] = mapped_column(Float, default=5.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    is_up: Mapped[bool | None] = mapped_column(Boolean, default=None)
    last_latency_ms: Mapped[float | None] = mapped_column(Float, default=None)
    last_error: Mapped[str | None] = mapped_column(String(255), default=None)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    server: Mapped[Server] = relationship()
