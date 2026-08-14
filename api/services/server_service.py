"""Server inventory logic and status aggregation."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.config import Settings, get_settings
from api.models import (
    AgentToken,
    Alert,
    AlertSeverity,
    AlertStatus,
    ExecutionStatus,
    Metric,
    Server,
    ServerStatus,
    ServiceState,
    ServiceStatus,
)
from api.models.automation import AutomationExecution
from api.schemas.server import ServerSummary
from api.security import generate_agent_token
from api.utils import format_uptime, humanize_seconds, seconds_since, utcnow


class ServerAlreadyExists(ValueError):
    """Raised when a hostname is already registered."""


def get_server(db: Session, server_id: int) -> Server | None:
    return db.get(Server, server_id)


def get_server_by_hostname(db: Session, hostname: str) -> Server | None:
    stmt = select(Server).where(func.lower(Server.hostname) == hostname.lower())
    return db.execute(stmt).scalars().first()


def create_server(db: Session, data: dict, commit: bool = True) -> Server:
    hostname = data["hostname"]
    if get_server_by_hostname(db, hostname) is not None:
        raise ServerAlreadyExists(f"hostname '{hostname}' is already registered")
    server = Server(**data)
    db.add(server)
    if commit:
        db.commit()
        db.refresh(server)
    else:
        db.flush()
    return server


def list_servers(
    db: Session,
    *,
    environment: str | None = None,
    active_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Server], int]:
    stmt = select(Server)
    if environment:
        stmt = stmt.where(Server.environment == environment)
    if active_only:
        stmt = stmt.where(Server.is_active.is_(True))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(Server.hostname).limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)


def latest_metric(db: Session, server_id: int) -> Metric | None:
    stmt = (
        select(Metric)
        .where(Metric.server_id == server_id)
        .order_by(Metric.timestamp.desc(), Metric.id.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def compute_status(
    server: Server,
    *,
    has_critical_alert: bool = False,
    has_warning_alert: bool = False,
    settings: Settings | None = None,
) -> ServerStatus:
    """Derive the aggregated status shown on the dashboard."""
    settings = settings or get_settings()
    if not server.is_active:
        return ServerStatus.UNKNOWN
    if server.last_seen_at is None:
        return ServerStatus.UNKNOWN

    cutoff = utcnow() - timedelta(seconds=settings.offline_after_seconds)
    if server.last_seen_at < cutoff:
        return ServerStatus.OFFLINE
    if has_critical_alert:
        return ServerStatus.CRITICAL
    if has_warning_alert:
        return ServerStatus.WARNING
    return ServerStatus.ONLINE


def _alert_counts(db: Session, server_ids: list[int]) -> dict[int, dict[str, int]]:
    if not server_ids:
        return {}
    stmt = (
        select(Alert.server_id, Alert.severity, func.count(Alert.id))
        .where(Alert.server_id.in_(server_ids), Alert.status == AlertStatus.ACTIVE)
        .group_by(Alert.server_id, Alert.severity)
    )
    counts: dict[int, dict[str, int]] = {}
    for server_id, severity, count in db.execute(stmt).all():
        entry = counts.setdefault(server_id, {"total": 0, "critical": 0, "warning": 0})
        entry["total"] += count
        if severity == AlertSeverity.CRITICAL:
            entry["critical"] += count
        elif severity == AlertSeverity.WARNING:
            entry["warning"] += count
    return counts


def _service_counts(db: Session, server_ids: list[int]) -> dict[int, dict[str, int]]:
    if not server_ids:
        return {}
    stmt = (
        select(ServiceStatus.server_id, ServiceStatus.state, func.count(ServiceStatus.id))
        .where(ServiceStatus.server_id.in_(server_ids))
        .group_by(ServiceStatus.server_id, ServiceStatus.state)
    )
    counts: dict[int, dict[str, int]] = {}
    for server_id, state, count in db.execute(stmt).all():
        entry = counts.setdefault(server_id, {"total": 0, "running": 0, "stopped": 0})
        entry["total"] += count
        if state == ServiceState.RUNNING:
            entry["running"] += count
        elif state == ServiceState.STOPPED:
            entry["stopped"] += count
    return counts


def build_summaries(
    db: Session, servers: list[Server], settings: Settings | None = None
) -> list[ServerSummary]:
    """Attach live status, latest metrics and counters to a list of servers."""
    settings = settings or get_settings()
    server_ids = [server.id for server in servers]
    alerts = _alert_counts(db, server_ids)
    services = _service_counts(db, server_ids)

    summaries: list[ServerSummary] = []
    for server in servers:
        metric = latest_metric(db, server.id)
        alert_info = alerts.get(server.id, {})
        service_info = services.get(server.id, {})
        status = compute_status(
            server,
            has_critical_alert=alert_info.get("critical", 0) > 0,
            has_warning_alert=alert_info.get("warning", 0) > 0,
            settings=settings,
        )
        summaries.append(
            ServerSummary(
                **{
                    "id": server.id,
                    "hostname": server.hostname,
                    "display_name": server.display_name,
                    "os": server.os,
                    "ip_address": server.ip_address,
                    "environment": server.environment,
                    "description": server.description,
                    "tags": server.tags,
                    "is_active": server.is_active,
                    "created_at": server.created_at,
                    "last_seen_at": server.last_seen_at,
                },
                status=status,
                cpu_percent=metric.cpu_percent if metric else None,
                memory_percent=metric.memory_percent if metric else None,
                disk_percent=metric.disk_percent if metric else None,
                uptime_seconds=metric.uptime_seconds if metric else None,
                uptime_human=format_uptime(metric.uptime_seconds) if metric else None,
                last_seen_human=humanize_seconds(seconds_since(server.last_seen_at)),
                active_alerts=alert_info.get("total", 0),
                services_total=service_info.get("total", 0),
                services_running=service_info.get("running", 0),
            )
        )
    return summaries


def issue_agent_token(
    db: Session, server: Server, name: str = "default", commit: bool = True
) -> tuple[AgentToken, str]:
    """Create an agent token; the plaintext value is returned only here."""
    plaintext, prefix, token_hash = generate_agent_token()
    token = AgentToken(
        server_id=server.id, name=name, token_prefix=prefix, token_hash=token_hash
    )
    db.add(token)
    if commit:
        db.commit()
        db.refresh(token)
    else:
        db.flush()
    return token, plaintext


def infrastructure_counters(db: Session, summaries: list[ServerSummary]) -> dict[str, int]:
    """Aggregate dashboard counters from the per-server summaries."""
    counters = {
        "servers_total": len(summaries),
        "servers_online": 0,
        "servers_warning": 0,
        "servers_critical": 0,
        "servers_offline": 0,
    }
    for summary in summaries:
        key = f"servers_{summary.status.value}"
        if key in counters:
            counters[key] += 1

    counters["alerts_active"] = int(
        db.scalar(
            select(func.count(Alert.id)).where(Alert.status == AlertStatus.ACTIVE)
        )
        or 0
    )
    counters["alerts_critical"] = int(
        db.scalar(
            select(func.count(Alert.id)).where(
                Alert.status == AlertStatus.ACTIVE,
                Alert.severity == AlertSeverity.CRITICAL,
            )
        )
        or 0
    )
    counters["services_down"] = int(
        db.scalar(
            select(func.count(ServiceStatus.id)).where(
                ServiceStatus.state == ServiceState.STOPPED
            )
        )
        or 0
    )
    counters["executions_pending"] = int(
        db.scalar(
            select(func.count(AutomationExecution.id)).where(
                AutomationExecution.status.in_(
                    [ExecutionStatus.PENDING, ExecutionStatus.RUNNING]
                )
            )
        )
        or 0
    )
    return counters
