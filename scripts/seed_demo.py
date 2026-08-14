"""Populate InfraPilot with the demo infrastructure shown in the README.

Usage::

    python scripts/seed_demo.py            # create demo data
    python scripts/seed_demo.py --reset    # drop everything first
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.database import drop_db, init_db, session_scope  # noqa: E402
from api.models import (  # noqa: E402
    CheckType,
    EndpointCheck,
    Role,
    ServiceState,
)
from api.schemas.metric import AgentReport, AgentServiceReport  # noqa: E402
from api.services import (  # noqa: E402
    automation_service,
    metric_service,
    server_service,
    user_service,
)
from api.utils import utcnow  # noqa: E402

DEMO_PASSWORD = "InfraPilot123!"

SERVERS = [
    {
        "hostname": "srv-sql-01",
        "display_name": "SQL Server",
        "os": "Windows Server 2022",
        "ip_address": "10.0.0.20",
        "environment": "production",
        "cpu": 28.0,
        "memory": 61.0,
        "disk": 68.0,
        "services": [("sqlserver", ServiceState.RUNNING), ("W32Time", ServiceState.RUNNING)],
        "tasks": [("Restart SQL Server", "restart_service", {"service": "MSSQLSERVER"})],
    },
    {
        "hostname": "srv-web-01",
        "display_name": "Web frontend",
        "os": "Debian 13",
        "ip_address": "10.0.0.10",
        "environment": "production",
        "cpu": 12.0,
        "memory": 37.0,
        "disk": 42.0,
        "services": [("nginx", ServiceState.RUNNING), ("docker", ServiceState.RUNNING)],
        "tasks": [
            ("Restart nginx", "restart_service", {"service": "nginx"}),
            ("List containers", "docker_ps", {}),
        ],
    },
    {
        "hostname": "nas-01",
        "display_name": "Backup NAS",
        "os": "Debian 12",
        "ip_address": "10.0.0.30",
        "environment": "production",
        "cpu": 6.0,
        "memory": 24.0,
        "disk": 87.0,  # above the disk threshold -> warning
        "services": [("smbd", ServiceState.RUNNING)],
        "tasks": [("Check disk space", "check_disk_space", {})],
    },
    {
        "hostname": "srv-app-02",
        "display_name": "Application server",
        "os": "Ubuntu 24.04",
        "ip_address": "10.0.0.40",
        "environment": "staging",
        "cpu": 44.0,
        "memory": 58.0,
        "disk": 51.0,
        "services": [("app", ServiceState.STOPPED)],  # critical service down
        "tasks": [("Restart app", "restart_service", {"service": "app"})],
    },
]


def seed(reset: bool = False) -> None:
    if reset:
        drop_db()
    init_db()

    with session_scope() as db:
        admin = user_service.get_by_username(db, "admin")
        if admin is None:
            admin = user_service.create_user(
                db, username="admin", password=DEMO_PASSWORD, role=Role.ADMIN,
                email="admin@infrapilot.local", commit=False,
            )
        for username, role in (("operator", Role.OPERATOR), ("viewer", Role.VIEWER)):
            if user_service.get_by_username(db, username) is None:
                user_service.create_user(
                    db, username=username, password=DEMO_PASSWORD, role=role, commit=False
                )

        for spec in SERVERS:
            if server_service.get_server_by_hostname(db, spec["hostname"]):
                continue
            server = server_service.create_server(
                db,
                {
                    "hostname": spec["hostname"],
                    "display_name": spec["display_name"],
                    "os": spec["os"],
                    "ip_address": spec["ip_address"],
                    "environment": spec["environment"],
                },
                commit=False,
            )
            _, plaintext = server_service.issue_agent_token(db, server, "demo", commit=False)
            print(f"  agent token for {server.hostname}: {plaintext}")

            # A short history so the charts and stats have something to show.
            for minutes in range(30, 0, -2):
                report = AgentReport(
                    hostname=server.hostname,
                    os=spec["os"],
                    ip_address=spec["ip_address"],
                    agent_version="0.5.0",
                    cpu_percent=max(0.0, min(100.0, spec["cpu"] + random.uniform(-6, 6))),
                    memory_percent=max(0.0, min(100.0, spec["memory"] + random.uniform(-4, 4))),
                    disk_percent=spec["disk"],
                    uptime_seconds=843920,
                    services=[
                        AgentServiceReport(name=name, state=state)
                        for name, state in spec["services"]
                    ],
                )
                metric, _, _ = metric_service.ingest_report(db, server, report)
                metric.timestamp = utcnow() - timedelta(minutes=minutes)
            server.last_seen_at = utcnow()

            db.add(
                EndpointCheck(
                    server_id=server.id,
                    name=f"{server.hostname}-http",
                    check_type=CheckType.HTTP,
                    target=f"http://{spec['ip_address']}/",
                    is_active=False,  # demo targets are not reachable
                )
            )

            for name, task_key, parameters in spec["tasks"]:
                automation_service.create_task(
                    db,
                    name=name,
                    task_key=task_key,
                    server=server,
                    parameters=parameters,
                    description=None,
                    created_by=admin.username,
                    commit=False,
                )

    print("\nDemo data created.")
    print(f"  admin / {DEMO_PASSWORD}")
    print(f"  operator / {DEMO_PASSWORD}")
    print(f"  viewer / {DEMO_PASSWORD}")
    print("\nStart the API with:  uvicorn api.main:app --reload")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="drop every table first")
    args = parser.parse_args()
    seed(reset=args.reset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
