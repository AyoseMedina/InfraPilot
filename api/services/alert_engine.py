"""Threshold based alert engine.

The engine is deliberately idempotent: evaluating the same state twice never
produces duplicate alerts. For every ``(server, alert_type, subject)`` triple
at most one alert can be ``active``; when the condition clears, that alert is
resolved instead of a new one being created.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import Settings, get_settings
from api.models import (
    Alert,
    AlertSeverity,
    AlertStatus,
    AlertType,
    EndpointCheck,
    Metric,
    Server,
    ServiceState,
    ServiceStatus,
)
from api.utils import utcnow


@dataclass
class EvaluationResult:
    """Alerts opened and resolved during one evaluation pass."""

    opened: list[Alert] = field(default_factory=list)
    resolved: list[Alert] = field(default_factory=list)

    def merge(self, other: EvaluationResult) -> EvaluationResult:
        self.opened.extend(other.opened)
        self.resolved.extend(other.resolved)
        return self

    @property
    def summary(self) -> tuple[int, int]:
        return len(self.opened), len(self.resolved)


def find_active_alert(
    db: Session, server_id: int, alert_type: AlertType, subject: str | None = None
) -> Alert | None:
    stmt = select(Alert).where(
        Alert.server_id == server_id,
        Alert.alert_type == alert_type,
        Alert.status == AlertStatus.ACTIVE,
        Alert.subject.is_(None) if subject is None else Alert.subject == subject,
    )
    return db.execute(stmt).scalars().first()


def open_alert(
    db: Session,
    *,
    server_id: int,
    alert_type: AlertType,
    message: str,
    severity: AlertSeverity = AlertSeverity.WARNING,
    subject: str | None = None,
    value: float | None = None,
    threshold: float | None = None,
) -> Alert | None:
    """Open an alert, or refresh the existing active one.

    Returns the newly created alert, or ``None`` when one was already active.
    """
    existing = find_active_alert(db, server_id, alert_type, subject)
    if existing is not None:
        existing.message = message
        existing.value = value
        existing.severity = severity
        existing.updated_at = utcnow()
        db.flush()
        return None

    alert = Alert(
        server_id=server_id,
        alert_type=alert_type,
        severity=severity,
        status=AlertStatus.ACTIVE,
        subject=subject,
        message=message,
        value=value,
        threshold=threshold,
    )
    db.add(alert)
    db.flush()
    return alert


def resolve_alert(
    db: Session, server_id: int, alert_type: AlertType, subject: str | None = None
) -> Alert | None:
    """Resolve the active alert for this condition, if any."""
    alert = find_active_alert(db, server_id, alert_type, subject)
    if alert is None:
        return None
    now = utcnow()
    alert.status = AlertStatus.RESOLVED
    alert.resolved_at = now
    alert.updated_at = now
    db.flush()
    return alert


#: Fraction of the window that must actually contain samples for a "sustained"
#: condition to be trusted.
COVERAGE_RATIO = 0.8


def _cpu_sustained(db: Session, server_id: int, settings: Settings) -> tuple[bool, float]:
    """Whether CPU stayed above the threshold for the configured window.

    Requires at least two samples spanning most of the window, so a single
    spike — or a burst of samples from an agent that just started — can never
    be mistaken for a sustained condition.
    """
    window = timedelta(minutes=settings.cpu_sustained_minutes)
    window_start = utcnow() - window
    stmt = (
        select(Metric.cpu_percent, Metric.timestamp)
        .where(Metric.server_id == server_id, Metric.timestamp >= window_start)
        .order_by(Metric.timestamp.asc())
    )
    rows = db.execute(stmt).all()
    if not rows:
        return False, 0.0

    values = [row[0] for row in rows]
    oldest = rows[0][1]
    peak = max(values)
    covered = len(values) >= 2 and (utcnow() - oldest) >= window * COVERAGE_RATIO
    sustained = covered and all(value > settings.cpu_threshold for value in values)
    return sustained, peak


def evaluate_metric(
    db: Session, server: Server, metric: Metric, settings: Settings | None = None
) -> EvaluationResult:
    """Evaluate resource thresholds for a freshly ingested metric."""
    settings = settings or get_settings()
    result = EvaluationResult()

    # --- CPU (sustained) --------------------------------------------------
    sustained, peak = _cpu_sustained(db, server.id, settings)
    if sustained:
        alert = open_alert(
            db,
            server_id=server.id,
            alert_type=AlertType.CPU_HIGH,
            severity=AlertSeverity.CRITICAL,
            message=(
                f"CPU above {settings.cpu_threshold:.0f}% for more than "
                f"{settings.cpu_sustained_minutes} minutes (peak {peak:.1f}%)"
            ),
            value=metric.cpu_percent,
            threshold=settings.cpu_threshold,
        )
        if alert:
            result.opened.append(alert)
    elif metric.cpu_percent <= settings.cpu_threshold:
        resolved = resolve_alert(db, server.id, AlertType.CPU_HIGH)
        if resolved:
            result.resolved.append(resolved)

    # --- Memory -----------------------------------------------------------
    if metric.memory_percent > settings.memory_threshold:
        alert = open_alert(
            db,
            server_id=server.id,
            alert_type=AlertType.MEMORY_HIGH,
            severity=AlertSeverity.CRITICAL,
            message=f"Memory usage at {metric.memory_percent:.1f}% (threshold {settings.memory_threshold:.0f}%)",
            value=metric.memory_percent,
            threshold=settings.memory_threshold,
        )
        if alert:
            result.opened.append(alert)
    else:
        resolved = resolve_alert(db, server.id, AlertType.MEMORY_HIGH)
        if resolved:
            result.resolved.append(resolved)

    # --- Disk -------------------------------------------------------------
    if metric.disk_percent > settings.disk_threshold:
        alert = open_alert(
            db,
            server_id=server.id,
            alert_type=AlertType.DISK_HIGH,
            severity=AlertSeverity.WARNING,
            message=f"Disk usage at {metric.disk_percent:.1f}% (threshold {settings.disk_threshold:.0f}%)",
            value=metric.disk_percent,
            threshold=settings.disk_threshold,
        )
        if alert:
            result.opened.append(alert)
    else:
        resolved = resolve_alert(db, server.id, AlertType.DISK_HIGH)
        if resolved:
            result.resolved.append(resolved)

    # A report proves the server is reachable again.
    reconnected = resolve_alert(db, server.id, AlertType.SERVER_OFFLINE)
    if reconnected:
        result.resolved.append(reconnected)

    return result


def evaluate_services(db: Session, server: Server) -> EvaluationResult:
    """Raise or clear alerts for critical services on a server."""
    result = EvaluationResult()
    stmt = select(ServiceStatus).where(ServiceStatus.server_id == server.id)
    for service in db.execute(stmt).scalars().all():
        if not service.is_critical:
            continue
        if service.state == ServiceState.STOPPED:
            alert = open_alert(
                db,
                server_id=server.id,
                alert_type=AlertType.SERVICE_DOWN,
                severity=AlertSeverity.CRITICAL,
                subject=service.name,
                message=f"Critical service '{service.name}' is not running",
            )
            if alert:
                result.opened.append(alert)
        elif service.state == ServiceState.RUNNING:
            resolved = resolve_alert(
                db, server.id, AlertType.SERVICE_DOWN, subject=service.name
            )
            if resolved:
                result.resolved.append(resolved)
    return result


def evaluate_offline_servers(
    db: Session, settings: Settings | None = None
) -> EvaluationResult:
    """Open ``server_offline`` alerts for servers that stopped reporting."""
    settings = settings or get_settings()
    result = EvaluationResult()
    cutoff = utcnow() - timedelta(seconds=settings.offline_after_seconds)

    stmt = select(Server).where(Server.is_active.is_(True))
    for server in db.execute(stmt).scalars().all():
        if server.last_seen_at is None or server.last_seen_at < cutoff:
            last_seen = (
                server.last_seen_at.isoformat(timespec="seconds") + "Z"
                if server.last_seen_at
                else "never"
            )
            alert = open_alert(
                db,
                server_id=server.id,
                alert_type=AlertType.SERVER_OFFLINE,
                severity=AlertSeverity.CRITICAL,
                message=f"Server '{server.hostname}' is offline (last seen: {last_seen})",
            )
            if alert:
                result.opened.append(alert)
    return result


def evaluate_endpoint_check(
    db: Session, check: EndpointCheck, is_up: bool, error: str | None = None
) -> EvaluationResult:
    """Raise or clear the alert attached to an HTTP/TCP check."""
    from api.models.enums import CheckType

    result = EvaluationResult()
    alert_type = AlertType.HTTP_DOWN if check.check_type == CheckType.HTTP else AlertType.TCP_DOWN

    if is_up:
        resolved = resolve_alert(db, check.server_id, alert_type, subject=check.name)
        if resolved:
            result.resolved.append(resolved)
    else:
        message = f"{check.check_type.value.upper()} check '{check.name}' is down"
        if error:
            message = f"{message}: {error}"
        alert = open_alert(
            db,
            server_id=check.server_id,
            alert_type=alert_type,
            severity=AlertSeverity.CRITICAL,
            subject=check.name,
            message=message,
        )
        if alert:
            result.opened.append(alert)
    return result
