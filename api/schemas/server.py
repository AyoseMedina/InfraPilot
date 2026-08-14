"""Server inventory and agent token schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from api.models.enums import ServerStatus
from api.utils import UTCDateTime

HOSTNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$"


class ServerBase(BaseModel):
    hostname: str = Field(min_length=1, max_length=255, pattern=HOSTNAME_PATTERN)
    display_name: str | None = Field(default=None, max_length=255)
    os: str | None = Field(default=None, max_length=128)
    ip_address: str | None = Field(default=None, max_length=64)
    environment: str = Field(default="production", max_length=32)
    description: str | None = None
    tags: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class ServerCreate(ServerBase):
    pass


class ServerUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    os: str | None = Field(default=None, max_length=128)
    ip_address: str | None = Field(default=None, max_length=64)
    environment: str | None = Field(default=None, max_length=32)
    description: str | None = None
    tags: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class ServerRead(ServerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: UTCDateTime
    last_seen_at: UTCDateTime | None = None


class ServerSummary(ServerRead):
    """Server plus its live status and latest metric sample."""

    status: ServerStatus = ServerStatus.UNKNOWN
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    uptime_seconds: int | None = None
    uptime_human: str | None = None
    last_seen_human: str = "never"
    active_alerts: int = 0
    services_total: int = 0
    services_running: int = 0


class AgentTokenCreate(BaseModel):
    name: str = Field(default="default", min_length=1, max_length=128)


class AgentTokenRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    name: str
    token_prefix: str
    is_active: bool
    created_at: UTCDateTime
    last_used_at: UTCDateTime | None = None


class AgentTokenCreated(AgentTokenRead):
    """Returned once, on creation: contains the plaintext token."""

    token: str
