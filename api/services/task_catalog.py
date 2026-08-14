"""Whitelist of automation tasks InfraPilot is allowed to run.

This module is the single source of truth shared by the API (which validates
and stores task definitions) and by the agent (which executes them). A task
that is not declared here can never be scheduled nor executed, which is how
InfraPilot avoids exposing an unrestricted remote shell.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Conservative identifier pattern for service / container / database names.
SAFE_NAME = r"^[A-Za-z0-9][A-Za-z0-9._@$-]{0,63}$"
SAFE_PATH_KEY = r"^[A-Za-z0-9_-]{1,32}$"


class TaskValidationError(ValueError):
    """Raised when task parameters do not satisfy the catalog specification."""


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    description: str
    required: bool = True
    pattern: str | None = SAFE_NAME
    default: Any | None = None
    choices: tuple[str, ...] | None = None
    kind: str = "string"  # string | integer | boolean

    def validate(self, raw: Any) -> Any:
        if self.kind == "integer":
            try:
                return int(raw)
            except (TypeError, ValueError) as exc:
                raise TaskValidationError(
                    f"parameter '{self.name}' must be an integer"
                ) from exc
        if self.kind == "boolean":
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str) and raw.lower() in {"true", "false", "1", "0"}:
                return raw.lower() in {"true", "1"}
            raise TaskValidationError(f"parameter '{self.name}' must be a boolean")

        if not isinstance(raw, str):
            raise TaskValidationError(f"parameter '{self.name}' must be a string")
        value = raw.strip()
        if self.choices is not None and value not in self.choices:
            allowed = ", ".join(self.choices)
            raise TaskValidationError(
                f"parameter '{self.name}' must be one of: {allowed}"
            )
        if self.pattern and not re.match(self.pattern, value):
            raise TaskValidationError(
                f"parameter '{self.name}' has an invalid value: {raw!r}"
            )
        return value


@dataclass(frozen=True)
class TaskDefinition:
    key: str
    display_name: str
    description: str
    platforms: tuple[str, ...] = ("linux", "windows")
    dangerous: bool = False
    parameters: tuple[ParameterSpec, ...] = field(default_factory=tuple)

    def validate_parameters(self, provided: dict[str, Any] | None) -> dict[str, Any]:
        """Validate and normalise the parameters for this task.

        Unknown parameters are rejected outright rather than ignored, so that a
        typo can never silently change what gets executed.
        """
        provided = dict(provided or {})
        known = {spec.name for spec in self.parameters}
        unknown = sorted(set(provided) - known)
        if unknown:
            raise TaskValidationError(
                f"unknown parameter(s) for task '{self.key}': {', '.join(unknown)}"
            )

        cleaned: dict[str, Any] = {}
        for spec in self.parameters:
            if spec.name in provided and provided[spec.name] is not None:
                cleaned[spec.name] = spec.validate(provided[spec.name])
            elif spec.default is not None:
                cleaned[spec.name] = spec.default
            elif spec.required:
                raise TaskValidationError(
                    f"missing required parameter '{spec.name}' for task '{self.key}'"
                )
        return cleaned


TASK_CATALOG: dict[str, TaskDefinition] = {
    task.key: task
    for task in (
        TaskDefinition(
            key="restart_service",
            display_name="Restart service",
            description="Restart a system service (systemd on Linux, SCM on Windows).",
            dangerous=True,
            parameters=(
                ParameterSpec("service", "Name of the service to restart."),
            ),
        ),
        TaskDefinition(
            key="start_service",
            display_name="Start service",
            description="Start a stopped system service.",
            parameters=(ParameterSpec("service", "Name of the service to start."),),
        ),
        TaskDefinition(
            key="stop_service",
            display_name="Stop service",
            description="Stop a running system service.",
            dangerous=True,
            parameters=(ParameterSpec("service", "Name of the service to stop."),),
        ),
        TaskDefinition(
            key="service_status",
            display_name="Check service status",
            description="Report whether a service is running.",
            parameters=(ParameterSpec("service", "Name of the service to inspect."),),
        ),
        TaskDefinition(
            key="restart_docker_container",
            display_name="Restart Docker container",
            description="Restart a Docker container by name.",
            dangerous=True,
            parameters=(
                ParameterSpec("container", "Name of the Docker container."),
            ),
        ),
        TaskDefinition(
            key="docker_ps",
            display_name="List Docker containers",
            description="List the running Docker containers.",
            parameters=(),
        ),
        TaskDefinition(
            key="database_backup",
            display_name="Run database backup",
            description="Run a backup of a configured database into the backup directory.",
            parameters=(
                ParameterSpec(
                    "engine",
                    "Database engine.",
                    choices=("postgresql", "mysql", "sqlserver", "sqlite"),
                ),
                ParameterSpec("database", "Database name."),
            ),
        ),
        TaskDefinition(
            key="rotate_logs",
            display_name="Rotate logs",
            description="Rotate one of the log directories declared in the agent config.",
            parameters=(
                ParameterSpec(
                    "target",
                    "Key of a log directory declared in the agent configuration.",
                    pattern=SAFE_PATH_KEY,
                ),
                ParameterSpec(
                    "keep_days",
                    "Delete rotated files older than this many days.",
                    required=False,
                    kind="integer",
                    default=14,
                    pattern=None,
                ),
            ),
        ),
        TaskDefinition(
            key="clear_temp_files",
            display_name="Clear temporary files",
            description="Remove files older than N days from the system temp directory.",
            parameters=(
                ParameterSpec(
                    "older_than_days",
                    "Only remove files older than this many days.",
                    required=False,
                    kind="integer",
                    default=7,
                    pattern=None,
                ),
            ),
        ),
        TaskDefinition(
            key="check_disk_space",
            display_name="Check disk space",
            description="Report free space on every mounted volume.",
            parameters=(),
        ),
        TaskDefinition(
            key="test_database_connectivity",
            display_name="Test database connectivity",
            description="Open a TCP connection to a database endpoint declared in the agent config.",
            parameters=(
                ParameterSpec(
                    "target",
                    "Key of a database endpoint declared in the agent configuration.",
                    pattern=SAFE_PATH_KEY,
                ),
            ),
        ),
        TaskDefinition(
            key="check_system_updates",
            display_name="Check system updates",
            description="List pending operating system updates.",
            parameters=(),
        ),
    )
}


def get_task_definition(task_key: str) -> TaskDefinition:
    """Return the definition for ``task_key`` or raise :class:`TaskValidationError`."""
    try:
        return TASK_CATALOG[task_key]
    except KeyError as exc:
        raise TaskValidationError(f"unknown automation task: {task_key!r}") from exc


def list_task_definitions() -> list[TaskDefinition]:
    return sorted(TASK_CATALOG.values(), key=lambda task: task.key)


def validate_task(task_key: str, parameters: dict[str, Any] | None) -> dict[str, Any]:
    """Validate a ``(task_key, parameters)`` pair against the catalog."""
    return get_task_definition(task_key).validate_parameters(parameters)
