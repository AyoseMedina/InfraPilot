"""Service state and endpoint check schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from api.models.enums import CheckType, ServiceState
from api.utils import UTCDateTime


class ServiceStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    name: str
    state: ServiceState
    detail: str | None = None
    is_critical: bool
    checked_at: UTCDateTime


class EndpointCheckCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    check_type: CheckType = CheckType.HTTP
    target: str = Field(min_length=1, max_length=512)
    port: int | None = Field(default=None, ge=1, le=65535)
    expected_status: int = Field(default=200, ge=100, le=599)
    timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    is_active: bool = True


class EndpointCheckUpdate(BaseModel):
    target: str | None = Field(default=None, min_length=1, max_length=512)
    port: int | None = Field(default=None, ge=1, le=65535)
    expected_status: int | None = Field(default=None, ge=100, le=599)
    timeout_seconds: float | None = Field(default=None, gt=0, le=60)
    is_active: bool | None = None


class EndpointCheckRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    name: str
    check_type: CheckType
    target: str
    port: int | None = None
    expected_status: int
    timeout_seconds: float
    is_active: bool
    is_up: bool | None = None
    last_latency_ms: float | None = None
    last_error: str | None = None
    last_checked_at: UTCDateTime | None = None
    created_at: UTCDateTime


class CheckRunResult(BaseModel):
    check_id: int
    name: str
    is_up: bool
    latency_ms: float | None = None
    error: str | None = None
