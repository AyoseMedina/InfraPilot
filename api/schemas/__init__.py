"""Pydantic schemas for the InfraPilot API."""

from api.schemas.alert import AlertRead, AlertThresholds, AlertWithServer
from api.schemas.audit import AuditLogRead
from api.schemas.automation import (
    AgentJob,
    AgentJobResult,
    AutomationExecutionRead,
    AutomationTaskCreate,
    AutomationTaskRead,
    AutomationTaskUpdate,
    ExecutionRequest,
    TaskDefinitionRead,
    TaskParameterSpec,
)
from api.schemas.common import HealthResponse, Message, Page
from api.schemas.dashboard import DashboardOverview, InfrastructureCounters
from api.schemas.metric import (
    AgentReport,
    AgentReportResponse,
    AgentServiceReport,
    MetricCreate,
    MetricRead,
    MetricStats,
)
from api.schemas.server import (
    AgentTokenCreate,
    AgentTokenCreated,
    AgentTokenRead,
    ServerCreate,
    ServerRead,
    ServerSummary,
    ServerUpdate,
)
from api.schemas.service import (
    CheckRunResult,
    EndpointCheckCreate,
    EndpointCheckRead,
    EndpointCheckUpdate,
    ServiceStatusRead,
)
from api.schemas.user import (
    LoginRequest,
    PasswordChangeRequest,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserRead,
    UserUpdate,
)

__all__ = [
    "AgentJob",
    "AgentJobResult",
    "AgentReport",
    "AgentReportResponse",
    "AgentServiceReport",
    "AgentTokenCreate",
    "AgentTokenCreated",
    "AgentTokenRead",
    "AlertRead",
    "AlertThresholds",
    "AlertWithServer",
    "AuditLogRead",
    "AutomationExecutionRead",
    "AutomationTaskCreate",
    "AutomationTaskRead",
    "AutomationTaskUpdate",
    "CheckRunResult",
    "DashboardOverview",
    "EndpointCheckCreate",
    "EndpointCheckRead",
    "EndpointCheckUpdate",
    "ExecutionRequest",
    "HealthResponse",
    "InfrastructureCounters",
    "LoginRequest",
    "Message",
    "MetricCreate",
    "MetricRead",
    "MetricStats",
    "Page",
    "PasswordChangeRequest",
    "RefreshRequest",
    "ServerCreate",
    "ServerRead",
    "ServerSummary",
    "ServerUpdate",
    "ServiceStatusRead",
    "TaskDefinitionRead",
    "TaskParameterSpec",
    "TokenResponse",
    "UserCreate",
    "UserRead",
    "UserUpdate",
]
