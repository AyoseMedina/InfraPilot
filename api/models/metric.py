"""Time-series metrics reported by the agents."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.models.server import Server
from api.utils import utcnow


class Metric(Base):
    """A single point-in-time sample of a server's resource usage."""

    __tablename__ = "metrics"
    __table_args__ = (Index("ix_metrics_server_ts", "server_id", "timestamp"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    cpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    memory_percent: Mapped[float] = mapped_column(Float, default=0.0)
    disk_percent: Mapped[float] = mapped_column(Float, default=0.0)
    memory_total_mb: Mapped[float | None] = mapped_column(Float, default=None)
    disk_total_gb: Mapped[float | None] = mapped_column(Float, default=None)
    uptime_seconds: Mapped[int | None] = mapped_column(Integer, default=None)
    load_average: Mapped[float | None] = mapped_column(Float, default=None)
    network_sent_mb: Mapped[float | None] = mapped_column(Float, default=None)
    network_recv_mb: Mapped[float | None] = mapped_column(Float, default=None)
    agent_version: Mapped[str | None] = mapped_column(String(32), default=None)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    server: Mapped[Server] = relationship(back_populates="metrics")
