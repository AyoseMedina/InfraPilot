"""Server inventory and agent credentials."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.utils import utcnow


class Server(Base):
    """A monitored machine (physical, virtual, NAS, appliance...)."""

    __tablename__ = "servers"

    id: Mapped[int] = mapped_column(primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), default=None)
    os: Mapped[str | None] = mapped_column(String(128), default=None)
    ip_address: Mapped[str | None] = mapped_column(String(64), default=None)
    environment: Mapped[str] = mapped_column(String(32), default="production")
    description: Mapped[str | None] = mapped_column(Text, default=None)
    tags: Mapped[str | None] = mapped_column(String(255), default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    metrics: Mapped[list["Metric"]] = relationship(  # noqa: F821
        back_populates="server", cascade="all, delete-orphan", passive_deletes=True
    )
    services: Mapped[list["ServiceStatus"]] = relationship(  # noqa: F821
        back_populates="server", cascade="all, delete-orphan", passive_deletes=True
    )
    alerts: Mapped[list["Alert"]] = relationship(  # noqa: F821
        back_populates="server", cascade="all, delete-orphan", passive_deletes=True
    )
    agent_tokens: Mapped[list["AgentToken"]] = relationship(
        back_populates="server", cascade="all, delete-orphan", passive_deletes=True
    )
    executions: Mapped[list["AutomationExecution"]] = relationship(  # noqa: F821
        back_populates="server", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<Server {self.hostname}>"


class AgentToken(Base):
    """Credential used by an agent to authenticate against the API.

    Only the SHA-256 digest is persisted; the plaintext value is shown once,
    when the token is created.
    """

    __tablename__ = "agent_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128), default="default")
    token_prefix: Mapped[str] = mapped_column(String(12), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    server: Mapped[Server] = relationship(back_populates="agent_tokens")
