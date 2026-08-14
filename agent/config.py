"""Agent configuration.

The agent is configured with environment variables, optionally seeded from a
JSON file (``--config agent.json``). Nothing sensitive is ever hardcoded: the
API token comes from ``INFRAPILOT_AGENT_TOKEN``.
"""

from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_SERVICES_LINUX = ("docker", "nginx", "ssh", "postgresql")
DEFAULT_SERVICES_WINDOWS = ("MSSQLSERVER", "W32Time", "Dnscache")


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass
class AgentConfig:
    """Everything the agent needs to know about itself and its API."""

    api_url: str = "http://localhost:8000"
    token: str = ""
    hostname: str = field(default_factory=socket.gethostname)
    interval_seconds: int = 30
    timeout_seconds: float = 10.0
    verify_tls: bool = True
    agent_version: str = "0.5.0"

    #: Services whose state is reported on every cycle.
    services: list[str] = field(default_factory=list)
    #: Services considered critical (an alert is raised when they stop).
    critical_services: list[str] = field(default_factory=list)
    #: Disk mount point used for the reported ``disk_percent``.
    disk_path: str = ""

    #: Named log directories that ``rotate_logs`` is allowed to touch.
    log_directories: dict[str, str] = field(default_factory=dict)
    #: Named ``host:port`` endpoints for ``test_database_connectivity``.
    database_endpoints: dict[str, str] = field(default_factory=dict)
    #: Connection settings per engine for ``database_backup``.
    databases: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: Where ``database_backup`` writes its dumps.
    backup_directory: str = "backups"

    @property
    def report_url(self) -> str:
        return f"{self.api_url.rstrip('/')}/api/v1/agent/report"

    @property
    def jobs_url(self) -> str:
        return f"{self.api_url.rstrip('/')}/api/v1/agent/jobs"

    def job_result_url(self, execution_id: int) -> str:
        return f"{self.api_url.rstrip('/')}/api/v1/agent/jobs/{execution_id}/result"

    def default_services(self, system: str) -> list[str]:
        if self.services:
            return self.services
        return list(
            DEFAULT_SERVICES_WINDOWS if system == "Windows" else DEFAULT_SERVICES_LINUX
        )


def load_config(path: str | Path | None = None) -> AgentConfig:
    """Build the agent configuration from a JSON file plus the environment."""
    data: dict[str, Any] = {}
    if path:
        config_path = Path(path)
        if not config_path.is_file():
            raise FileNotFoundError(f"agent config not found: {config_path}")
        data = json.loads(config_path.read_text(encoding="utf-8"))

    config = AgentConfig(
        api_url=os.getenv("INFRAPILOT_API_URL", data.get("api_url", "http://localhost:8000")),
        token=os.getenv("INFRAPILOT_AGENT_TOKEN", data.get("token", "")),
        hostname=os.getenv("INFRAPILOT_HOSTNAME", data.get("hostname", socket.gethostname())),
        interval_seconds=int(
            os.getenv("INFRAPILOT_AGENT_INTERVAL", data.get("interval_seconds", 30))
        ),
        timeout_seconds=float(
            os.getenv("INFRAPILOT_AGENT_TIMEOUT", data.get("timeout_seconds", 10.0))
        ),
        verify_tls=os.getenv("INFRAPILOT_AGENT_VERIFY_TLS", str(data.get("verify_tls", True)))
        .strip()
        .lower()
        not in {"0", "false", "no"},
        services=_split(os.getenv("INFRAPILOT_AGENT_SERVICES")) or list(data.get("services", [])),
        critical_services=_split(os.getenv("INFRAPILOT_AGENT_CRITICAL_SERVICES"))
        or list(data.get("critical_services", [])),
        disk_path=os.getenv("INFRAPILOT_AGENT_DISK_PATH", data.get("disk_path", "")),
        log_directories=dict(data.get("log_directories", {})),
        database_endpoints=dict(data.get("database_endpoints", {})),
        databases=dict(data.get("databases", {})),
        backup_directory=os.getenv(
            "INFRAPILOT_AGENT_BACKUP_DIR", data.get("backup_directory", "backups")
        ),
    )
    return config
