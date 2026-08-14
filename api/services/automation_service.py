"""Automation task management and job dispatching."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import (
    AutomationExecution,
    AutomationTask,
    ExecutionStatus,
    Server,
)
from api.schemas.automation import AgentJobResult
from api.services.task_catalog import TaskValidationError, validate_task
from api.utils import utcnow

#: Executions still queued after this many seconds are considered stale.
STALE_EXECUTION_SECONDS = 900


def create_task(
    db: Session,
    *,
    name: str,
    task_key: str,
    server: Server,
    parameters: dict[str, Any] | None,
    description: str | None,
    created_by: str | None,
    commit: bool = True,
) -> AutomationTask:
    """Create a task after validating it against the whitelist catalog."""
    cleaned = validate_task(task_key, parameters)
    task = AutomationTask(
        name=name,
        task_key=task_key,
        server_id=server.id,
        parameters=cleaned,
        description=description,
        created_by=created_by,
    )
    db.add(task)
    if commit:
        db.commit()
        db.refresh(task)
    else:
        db.flush()
    return task


def list_tasks(
    db: Session,
    *,
    server_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AutomationTask], int]:
    stmt = select(AutomationTask)
    if server_id is not None:
        stmt = stmt.where(AutomationTask.server_id == server_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(AutomationTask.id.desc())
    rows = db.execute(ordered.limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)


def enqueue_execution(
    db: Session,
    task: AutomationTask,
    *,
    requested_by: str | None,
    overrides: dict[str, Any] | None = None,
    commit: bool = True,
) -> AutomationExecution:
    """Queue a run of ``task``; the agent will pick it up on its next poll."""
    if not task.is_active:
        raise TaskValidationError(f"task '{task.name}' is disabled")

    merged: dict[str, Any] = {**(task.parameters or {}), **(overrides or {})}
    cleaned = validate_task(task.task_key, merged)

    execution = AutomationExecution(
        task_id=task.id,
        server_id=task.server_id,
        task_key=task.task_key,
        parameters=cleaned,
        status=ExecutionStatus.PENDING,
        requested_by=requested_by,
    )
    db.add(execution)
    if commit:
        db.commit()
        db.refresh(execution)
    else:
        db.flush()
    return execution


def list_executions(
    db: Session,
    *,
    server_id: int | None = None,
    task_id: int | None = None,
    status: ExecutionStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AutomationExecution], int]:
    stmt = select(AutomationExecution)
    if server_id is not None:
        stmt = stmt.where(AutomationExecution.server_id == server_id)
    if task_id is not None:
        stmt = stmt.where(AutomationExecution.task_id == task_id)
    if status is not None:
        stmt = stmt.where(AutomationExecution.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(AutomationExecution.created_at.desc(), AutomationExecution.id.desc())
    rows = db.execute(ordered.limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)


def claim_jobs(db: Session, server_id: int, limit: int = 5) -> list[AutomationExecution]:
    """Hand pending executions to an agent, marking them ``running``."""
    stmt = (
        select(AutomationExecution)
        .where(
            AutomationExecution.server_id == server_id,
            AutomationExecution.status == ExecutionStatus.PENDING,
        )
        .order_by(AutomationExecution.created_at.asc(), AutomationExecution.id.asc())
        .limit(limit)
    )
    jobs = list(db.execute(stmt).scalars().all())
    now = utcnow()
    for job in jobs:
        job.status = ExecutionStatus.RUNNING
        job.started_at = now
    db.flush()
    return jobs


def count_pending(db: Session, server_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(AutomationExecution.id)).where(
                AutomationExecution.server_id == server_id,
                AutomationExecution.status == ExecutionStatus.PENDING,
            )
        )
        or 0
    )


def complete_execution(
    db: Session, execution: AutomationExecution, result: AgentJobResult
) -> AutomationExecution:
    """Record the outcome an agent reported for a job."""
    execution.status = ExecutionStatus.SUCCESS if result.success else ExecutionStatus.FAILED
    execution.output = result.output
    execution.error = result.error
    execution.exit_code = result.exit_code
    execution.duration_ms = result.duration_ms
    execution.finished_at = utcnow()
    db.flush()
    return execution


def expire_stale_executions(
    db: Session, older_than_seconds: int = STALE_EXECUTION_SECONDS
) -> int:
    """Cancel executions that no agent ever completed."""
    from datetime import timedelta

    cutoff = utcnow() - timedelta(seconds=older_than_seconds)
    stmt = select(AutomationExecution).where(
        AutomationExecution.status.in_([ExecutionStatus.PENDING, ExecutionStatus.RUNNING]),
        AutomationExecution.created_at < cutoff,
    )
    stale = db.execute(stmt).scalars().all()
    for execution in stale:
        execution.status = ExecutionStatus.CANCELLED
        execution.error = "execution timed out: no agent reported a result"
        execution.finished_at = utcnow()
    db.flush()
    return len(stale)
