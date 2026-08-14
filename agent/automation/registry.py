"""Maps catalog task keys to their local executors."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from agent.automation import tasks
from agent.automation.tasks import TaskContext, TaskResult
from api.services.task_catalog import TASK_CATALOG, TaskValidationError, validate_task

logger = logging.getLogger("infrapilot.agent.automation")

Executor = Callable[[TaskContext, dict[str, Any]], TaskResult]

EXECUTORS: dict[str, Executor] = {
    "restart_service": tasks.restart_service,
    "start_service": tasks.start_service,
    "stop_service": tasks.stop_service,
    "service_status": tasks.service_status,
    "restart_docker_container": tasks.restart_docker_container,
    "docker_ps": tasks.docker_ps,
    "database_backup": tasks.database_backup,
    "rotate_logs": tasks.rotate_logs,
    "clear_temp_files": tasks.clear_temp_files,
    "check_disk_space": tasks.check_disk_space,
    "test_database_connectivity": tasks.test_database_connectivity,
    "check_system_updates": tasks.check_system_updates,
}


def missing_executors() -> list[str]:
    """Catalog entries this agent cannot run (should always be empty)."""
    return sorted(set(TASK_CATALOG) - set(EXECUTORS))


def execute(
    task_key: str, parameters: dict[str, Any] | None, ctx: TaskContext
) -> tuple[TaskResult, int]:
    """Validate and run a task; returns the result and its duration in ms.

    The parameters are validated against the shared catalog a second time here,
    so a compromised or buggy API can still never make an agent run something
    outside the whitelist.
    """
    started = time.perf_counter()

    executor = EXECUTORS.get(task_key)
    if executor is None:
        return (
            TaskResult(False, error=f"task '{task_key}' is not supported by this agent"),
            0,
        )

    try:
        cleaned = validate_task(task_key, parameters)
    except TaskValidationError as exc:
        return TaskResult(False, error=str(exc)), 0

    try:
        result = executor(ctx, cleaned)
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("task %s crashed", task_key)
        result = TaskResult(False, error=f"{type(exc).__name__}: {exc}")

    duration_ms = int((time.perf_counter() - started) * 1000)
    return result, duration_ms
