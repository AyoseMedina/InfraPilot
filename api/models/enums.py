"""Enumerations shared by models and schemas."""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    """Role based access control levels."""

    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


#: Higher number means more privileges.
ROLE_RANK: dict[Role, int] = {Role.VIEWER: 0, Role.OPERATOR: 1, Role.ADMIN: 2}


class ServerStatus(str, Enum):
    """Aggregated health of a monitored server."""

    ONLINE = "online"
    WARNING = "warning"
    CRITICAL = "critical"
    OFFLINE = "offline"
    UNKNOWN = "unknown"


class ServiceState(str, Enum):
    """State of a monitored service on a server."""

    RUNNING = "running"
    STOPPED = "stopped"
    UNKNOWN = "unknown"


class CheckType(str, Enum):
    """Type of remote availability check."""

    HTTP = "http"
    TCP = "tcp"


class AlertType(str, Enum):
    """Rule that produced an alert."""

    CPU_HIGH = "cpu_high"
    MEMORY_HIGH = "memory_high"
    DISK_HIGH = "disk_high"
    SERVER_OFFLINE = "server_offline"
    SERVICE_DOWN = "service_down"
    HTTP_DOWN = "http_down"
    TCP_DOWN = "tcp_down"


class AlertSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertStatus(str, Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class ExecutionStatus(str, Enum):
    """Life cycle of an automation execution."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AuditResult(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
