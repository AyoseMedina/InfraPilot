"""Dashboard aggregation schemas."""

from __future__ import annotations

from pydantic import BaseModel

from api.schemas.alert import AlertWithServer
from api.schemas.server import ServerSummary


class InfrastructureCounters(BaseModel):
    servers_total: int = 0
    servers_online: int = 0
    servers_warning: int = 0
    servers_critical: int = 0
    servers_offline: int = 0
    alerts_active: int = 0
    alerts_critical: int = 0
    services_down: int = 0
    executions_pending: int = 0


class DashboardOverview(BaseModel):
    counters: InfrastructureCounters
    servers: list[ServerSummary]
    recent_alerts: list[AlertWithServer]
