"""Automation tasks and their execution history."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.models.enums import ExecutionStatus
from api.models.server import Server
from api.utils import utcnow

_execution_status = Enum(
    ExecutionStatus,
    native_enum=False,
    length=16,
    values_callable=lambda e: [m.value for m in e],
)


class AutomationTask(Base):
    """A saved, pre-approved automation task bound to a server.

    ``task_key`` must exist in the server-side task registry; arbitrary
    commands can never be stored here.
    """

    __tablename__ = "automation_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    task_key: Mapped[str] = mapped_column(String(64), index=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    server: Mapped[Server] = relationship()
    executions: Mapped[list["AutomationExecution"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )


class AutomationExecution(Base):
    """One run of an automation task, dispatched to the server's agent."""

    __tablename__ = "automation_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("automation_tasks.id", ondelete="CASCADE"), index=True
    )
    server_id: Mapped[int] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    task_key: Mapped[str] = mapped_column(String(64))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[ExecutionStatus] = mapped_column(
        _execution_status, default=ExecutionStatus.PENDING, index=True
    )
    requested_by: Mapped[str | None] = mapped_column(String(64), default=None)
    output: Mapped[str | None] = mapped_column(Text, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    exit_code: Mapped[int | None] = mapped_column(Integer, default=None)
    duration_ms: Mapped[int | None] = mapped_column(Integer, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    task: Mapped[AutomationTask] = relationship(back_populates="executions")
    server: Mapped[Server] = relationship(back_populates="executions")
