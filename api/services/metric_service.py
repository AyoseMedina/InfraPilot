"""Metric ingestion, querying and retention."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.config import Settings, get_settings
from api.models import Metric, Server, ServiceStatus
from api.schemas.metric import AgentReport, MetricCreate, MetricStats
from api.services import alert_engine
from api.services.alert_engine import EvaluationResult
from api.utils import utcnow


def record_metric(
    db: Session, server: Server, data: MetricCreate, agent_version: str | None = None
) -> Metric:
    """Persist one metric sample and refresh the server's ``last_seen_at``."""
    metric = Metric(
        server_id=server.id,
        cpu_percent=data.cpu_percent,
        memory_percent=data.memory_percent,
        disk_percent=data.disk_percent,
        memory_total_mb=data.memory_total_mb,
        disk_total_gb=data.disk_total_gb,
        uptime_seconds=data.uptime_seconds,
        load_average=data.load_average,
        network_sent_mb=data.network_sent_mb,
        network_recv_mb=data.network_recv_mb,
        agent_version=agent_version,
        timestamp=utcnow(),
    )
    db.add(metric)
    server.last_seen_at = metric.timestamp
    db.flush()
    return metric


def upsert_services(db: Session, server: Server, report: AgentReport) -> int:
    """Insert or update the current state of the services a server reports."""
    if not report.services:
        return 0

    existing = {
        service.name: service
        for service in db.execute(
            select(ServiceStatus).where(ServiceStatus.server_id == server.id)
        )
        .scalars()
        .all()
    }
    now = utcnow()
    for item in report.services:
        service = existing.get(item.name)
        if service is None:
            service = ServiceStatus(server_id=server.id, name=item.name)
            db.add(service)
        service.state = item.state
        service.detail = item.detail
        service.is_critical = item.is_critical
        service.checked_at = now
    db.flush()
    return len(report.services)


def ingest_report(
    db: Session, server: Server, report: AgentReport, settings: Settings | None = None
) -> tuple[Metric, int, EvaluationResult]:
    """Full ingestion pipeline: metric + services + alert evaluation."""
    settings = settings or get_settings()

    if report.os and report.os != server.os:
        server.os = report.os
    if report.ip_address and report.ip_address != server.ip_address:
        server.ip_address = report.ip_address

    metric = record_metric(
        db,
        server,
        MetricCreate(
            cpu_percent=report.cpu_percent,
            memory_percent=report.memory_percent,
            disk_percent=report.disk_percent,
            memory_total_mb=report.memory_total_mb,
            disk_total_gb=report.disk_total_gb,
            uptime_seconds=report.uptime_seconds,
            load_average=report.load_average,
            network_sent_mb=report.network_sent_mb,
            network_recv_mb=report.network_recv_mb,
        ),
        agent_version=report.agent_version,
    )
    services_count = upsert_services(db, server, report)

    evaluation = alert_engine.evaluate_metric(db, server, metric, settings)
    evaluation.merge(alert_engine.evaluate_services(db, server))
    return metric, services_count, evaluation


def list_metrics(
    db: Session,
    server_id: int,
    *,
    since_minutes: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Metric], int]:
    stmt = select(Metric).where(Metric.server_id == server_id)
    if since_minutes is not None:
        stmt = stmt.where(Metric.timestamp >= utcnow() - timedelta(minutes=since_minutes))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(Metric.timestamp.desc(), Metric.id.desc())
    rows = db.execute(ordered.limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)


def metric_stats(db: Session, server_id: int, window_minutes: int = 60) -> MetricStats:
    """Aggregate CPU/RAM/disk over a time window."""
    since = utcnow() - timedelta(minutes=window_minutes)
    stmt = select(
        func.count(Metric.id),
        func.avg(Metric.cpu_percent),
        func.max(Metric.cpu_percent),
        func.avg(Metric.memory_percent),
        func.max(Metric.memory_percent),
        func.avg(Metric.disk_percent),
        func.max(Metric.disk_percent),
    ).where(Metric.server_id == server_id, Metric.timestamp >= since)

    count, cpu_avg, cpu_max, mem_avg, mem_max, disk_avg, disk_max = db.execute(stmt).one()

    def _round(value: float | None) -> float | None:
        return round(float(value), 2) if value is not None else None

    return MetricStats(
        server_id=server_id,
        window_minutes=window_minutes,
        samples=int(count or 0),
        cpu_avg=_round(cpu_avg),
        cpu_max=_round(cpu_max),
        memory_avg=_round(mem_avg),
        memory_max=_round(mem_max),
        disk_avg=_round(disk_avg),
        disk_max=_round(disk_max),
    )


def purge_old_metrics(db: Session, retention_days: int | None = None) -> int:
    """Delete metric samples older than the retention window."""
    settings = get_settings()
    days = retention_days if retention_days is not None else settings.metric_retention_days
    if days <= 0:
        return 0
    cutoff = utcnow() - timedelta(days=days)
    result = db.execute(delete(Metric).where(Metric.timestamp < cutoff))
    db.flush()
    return int(result.rowcount or 0)
