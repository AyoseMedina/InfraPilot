"""Automation schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from api.models.enums import ExecutionStatus
from api.utils import UTCDateTime


class TaskParameterSpec(BaseModel):
    name: str
    required: bool
    description: str
    pattern: str | None = None
    default: Any | None = None


class TaskDefinitionRead(BaseModel):
    """A task offered by the server-side whitelist registry."""

    key: str
    display_name: str
    description: str
    platforms: list[str]
    dangerous: bool
    parameters: list[TaskParameterSpec]


class AutomationTaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    task_key: str = Field(min_length=1, max_length=64)
    server_id: int
    parameters: dict[str, Any] = Field(default_factory=dict)
    description: str | None = None


class AutomationTaskUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    parameters: dict[str, Any] | None = None
    description: str | None = None
    is_active: bool | None = None


class AutomationTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    task_key: str
    server_id: int
    parameters: dict[str, Any]
    description: str | None = None
    is_active: bool
    created_by: str | None = None
    created_at: UTCDateTime


class ExecutionRequest(BaseModel):
    """Optional parameter overrides supplied when triggering a task."""

    parameters: dict[str, Any] = Field(default_factory=dict)


class AutomationExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    server_id: int
    task_key: str
    parameters: dict[str, Any]
    status: ExecutionStatus
    requested_by: str | None = None
    output: str | None = None
    error: str | None = None
    exit_code: int | None = None
    duration_ms: int | None = None
    created_at: UTCDateTime
    started_at: UTCDateTime | None = None
    finished_at: UTCDateTime | None = None


class AgentJob(BaseModel):
    """A job handed to an agent for execution."""

    execution_id: int
    task_key: str
    parameters: dict[str, Any]


class AgentJobResult(BaseModel):
    """Result posted back by an agent after running a job."""

    success: bool
    output: str | None = Field(default=None, max_length=20000)
    error: str | None = Field(default=None, max_length=5000)
    exit_code: int | None = None
    duration_ms: int | None = Field(default=None, ge=0)
