"""Metric and agent-report schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from api.models.enums import ServiceState
from api.utils import UTCDateTime


class MetricBase(BaseModel):
    cpu_percent: float = Field(ge=0, le=100)
    memory_percent: float = Field(ge=0, le=100)
    disk_percent: float = Field(ge=0, le=100)
    memory_total_mb: float | None = Field(default=None, ge=0)
    disk_total_gb: float | None = Field(default=None, ge=0)
    uptime_seconds: int | None = Field(default=None, ge=0)
    load_average: float | None = Field(default=None, ge=0)
    network_sent_mb: float | None = Field(default=None, ge=0)
    network_recv_mb: float | None = Field(default=None, ge=0)


class MetricCreate(MetricBase):
    pass


class MetricRead(MetricBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    agent_version: str | None = None
    timestamp: UTCDateTime


class MetricStats(BaseModel):
    """Aggregated metrics over a time window."""

    server_id: int
    window_minutes: int
    samples: int
    cpu_avg: float | None = None
    cpu_max: float | None = None
    memory_avg: float | None = None
    memory_max: float | None = None
    disk_avg: float | None = None
    disk_max: float | None = None


class AgentServiceReport(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    state: ServiceState = ServiceState.UNKNOWN
    detail: str | None = Field(default=None, max_length=255)
    is_critical: bool = True


class AgentReport(MetricBase):
    """Payload posted by an agent on every collection cycle."""

    hostname: str = Field(min_length=1, max_length=255)
    os: str | None = Field(default=None, max_length=128)
    ip_address: str | None = Field(default=None, max_length=64)
    agent_version: str | None = Field(default=None, max_length=32)
    services: list[AgentServiceReport] = Field(default_factory=list)


class AgentReportResponse(BaseModel):
    server_id: int
    metric_id: int
    accepted_services: int
    alerts_opened: int
    alerts_resolved: int
    pending_jobs: int
