"""The threshold based alert engine."""

from __future__ import annotations

from datetime import timedelta

import pytest

from api.config import get_settings
from api.models import Alert, AlertStatus, AlertType, Metric, ServiceState, ServiceStatus
from api.schemas.metric import AgentReport, AgentServiceReport
from api.services import alert_engine, metric_service
from api.utils import utcnow


def make_report(**overrides) -> AgentReport:
    payload = {
        "hostname": "srv-web-01",
        "cpu_percent": 10.0,
        "memory_percent": 20.0,
        "disk_percent": 30.0,
    }
    payload.update(overrides)
    return AgentReport(**payload)


def active_alerts(db, server_id, alert_type=None):
    query = db.query(Alert).filter(
        Alert.server_id == server_id, Alert.status == AlertStatus.ACTIVE
    )
    if alert_type is not None:
        query = query.filter(Alert.alert_type == alert_type)
    return query.all()


# ---------------------------------------------------------------------------
# Memory and disk
# ---------------------------------------------------------------------------
def test_memory_alert_opens_above_the_threshold(db, server):
    metric_service.ingest_report(db, server, make_report(memory_percent=95))
    db.commit()
    alerts = active_alerts(db, server.id, AlertType.MEMORY_HIGH)
    assert len(alerts) == 1
    assert alerts[0].severity.value == "critical"
    assert alerts[0].value == 95
    assert alerts[0].threshold == get_settings().memory_threshold


def test_memory_alert_is_not_duplicated(db, server):
    for _ in range(3):
        metric_service.ingest_report(db, server, make_report(memory_percent=95))
    db.commit()
    assert len(active_alerts(db, server.id, AlertType.MEMORY_HIGH)) == 1


def test_memory_alert_resolves_when_usage_drops(db, server):
    metric_service.ingest_report(db, server, make_report(memory_percent=95))
    db.commit()
    metric_service.ingest_report(db, server, make_report(memory_percent=40))
    db.commit()

    assert active_alerts(db, server.id, AlertType.MEMORY_HIGH) == []
    resolved = db.query(Alert).filter(Alert.alert_type == AlertType.MEMORY_HIGH).one()
    assert resolved.status == AlertStatus.RESOLVED
    assert resolved.resolved_at is not None


def test_disk_alert_uses_its_own_threshold(db, server):
    metric_service.ingest_report(db, server, make_report(disk_percent=87))
    db.commit()
    alerts = active_alerts(db, server.id, AlertType.DISK_HIGH)
    assert len(alerts) == 1
    assert alerts[0].severity.value == "warning"


def test_exactly_at_the_threshold_does_not_alert(db, server):
    settings = get_settings()
    metric_service.ingest_report(
        db, server, make_report(memory_percent=settings.memory_threshold)
    )
    db.commit()
    assert active_alerts(db, server.id, AlertType.MEMORY_HIGH) == []


# ---------------------------------------------------------------------------
# Sustained CPU
# ---------------------------------------------------------------------------
def test_single_cpu_spike_does_not_alert(db, server):
    metric_service.ingest_report(db, server, make_report(cpu_percent=99))
    db.commit()
    assert active_alerts(db, server.id, AlertType.CPU_HIGH) == []


def test_cpu_alert_needs_the_full_window_to_be_covered(db, server):
    """Samples must span the configured window, not just be numerous."""
    for _ in range(5):
        metric_service.ingest_report(db, server, make_report(cpu_percent=99))
    db.commit()
    assert active_alerts(db, server.id, AlertType.CPU_HIGH) == []


def backdated_metric(db, server, cpu: float, minutes_ago: float):
    """Insert a metric sample as if it had arrived ``minutes_ago`` minutes ago."""
    from api.schemas.metric import MetricCreate

    metric = metric_service.record_metric(
        db, server, MetricCreate(cpu_percent=cpu, memory_percent=10, disk_percent=10)
    )
    metric.timestamp = utcnow() - timedelta(minutes=minutes_ago)
    db.commit()
    return metric


def test_sustained_cpu_opens_a_critical_alert(db, server):
    settings = get_settings()
    window = settings.cpu_sustained_minutes
    backdated_metric(db, server, 98, window * 0.96)
    backdated_metric(db, server, 95, window * 0.5)

    metric_service.ingest_report(db, server, make_report(cpu_percent=97))
    db.commit()

    alerts = active_alerts(db, server.id, AlertType.CPU_HIGH)
    assert len(alerts) == 1
    assert f"{window} minutes" in alerts[0].message
    assert alerts[0].severity.value == "critical"
    assert alerts[0].value == 97


def test_a_single_low_sample_breaks_the_sustained_window(db, server):
    window = get_settings().cpu_sustained_minutes
    backdated_metric(db, server, 98, window * 0.96)
    backdated_metric(db, server, 5, window * 0.2)

    metric_service.ingest_report(db, server, make_report(cpu_percent=97))
    db.commit()
    assert active_alerts(db, server.id, AlertType.CPU_HIGH) == []


def test_sustained_cpu_resolves_once_usage_drops(db, server):
    window = get_settings().cpu_sustained_minutes
    backdated_metric(db, server, 98, window * 0.96)
    backdated_metric(db, server, 95, window * 0.5)
    metric_service.ingest_report(db, server, make_report(cpu_percent=97))
    db.commit()
    assert len(active_alerts(db, server.id, AlertType.CPU_HIGH)) == 1

    metric_service.ingest_report(db, server, make_report(cpu_percent=15))
    db.commit()
    assert active_alerts(db, server.id, AlertType.CPU_HIGH) == []


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------
def test_stopped_critical_service_raises_an_alert(db, server):
    report = make_report(
        services=[AgentServiceReport(name="nginx", state=ServiceState.STOPPED)]
    )
    metric_service.ingest_report(db, server, report)
    db.commit()

    alerts = active_alerts(db, server.id, AlertType.SERVICE_DOWN)
    assert len(alerts) == 1
    assert alerts[0].subject == "nginx"
    assert "nginx" in alerts[0].message


def test_non_critical_service_does_not_alert(db, server):
    report = make_report(
        services=[
            AgentServiceReport(name="cups", state=ServiceState.STOPPED, is_critical=False)
        ]
    )
    metric_service.ingest_report(db, server, report)
    db.commit()
    assert active_alerts(db, server.id, AlertType.SERVICE_DOWN) == []


def test_service_alerts_are_per_service(db, server):
    report = make_report(
        services=[
            AgentServiceReport(name="nginx", state=ServiceState.STOPPED),
            AgentServiceReport(name="docker", state=ServiceState.STOPPED),
        ]
    )
    metric_service.ingest_report(db, server, report)
    db.commit()
    subjects = {alert.subject for alert in active_alerts(db, server.id, AlertType.SERVICE_DOWN)}
    assert subjects == {"nginx", "docker"}


def test_service_alert_resolves_when_it_comes_back(db, server):
    metric_service.ingest_report(
        db, server, make_report(services=[AgentServiceReport(name="nginx", state=ServiceState.STOPPED)])
    )
    db.commit()
    metric_service.ingest_report(
        db, server, make_report(services=[AgentServiceReport(name="nginx", state=ServiceState.RUNNING)])
    )
    db.commit()
    assert active_alerts(db, server.id, AlertType.SERVICE_DOWN) == []


def test_unknown_service_state_leaves_the_alert_open(db, server):
    metric_service.ingest_report(
        db, server, make_report(services=[AgentServiceReport(name="nginx", state=ServiceState.STOPPED)])
    )
    db.commit()
    metric_service.ingest_report(
        db, server, make_report(services=[AgentServiceReport(name="nginx", state=ServiceState.UNKNOWN)])
    )
    db.commit()
    assert len(active_alerts(db, server.id, AlertType.SERVICE_DOWN)) == 1


# ---------------------------------------------------------------------------
# Offline detection
# ---------------------------------------------------------------------------
def test_server_that_never_reported_is_offline(db, server):
    result = alert_engine.evaluate_offline_servers(db)
    db.commit()
    assert len(result.opened) == 1
    assert result.opened[0].alert_type == AlertType.SERVER_OFFLINE


def test_recently_seen_server_is_not_offline(db, server):
    server.last_seen_at = utcnow()
    db.commit()
    assert alert_engine.evaluate_offline_servers(db).opened == []


def test_stale_server_becomes_offline(db, server):
    server.last_seen_at = utcnow() - timedelta(seconds=600)
    db.commit()
    assert len(alert_engine.evaluate_offline_servers(db).opened) == 1


def test_inactive_servers_are_skipped(db, server):
    server.is_active = False
    db.commit()
    assert alert_engine.evaluate_offline_servers(db).opened == []


def test_offline_alert_resolves_on_the_next_report(db, server):
    alert_engine.evaluate_offline_servers(db)
    db.commit()
    assert len(active_alerts(db, server.id, AlertType.SERVER_OFFLINE)) == 1

    metric_service.ingest_report(db, server, make_report())
    db.commit()
    assert active_alerts(db, server.id, AlertType.SERVER_OFFLINE) == []


def test_offline_alert_is_not_duplicated(db, server):
    alert_engine.evaluate_offline_servers(db)
    db.commit()
    alert_engine.evaluate_offline_servers(db)
    db.commit()
    assert len(active_alerts(db, server.id, AlertType.SERVER_OFFLINE)) == 1


# ---------------------------------------------------------------------------
# Engine primitives
# ---------------------------------------------------------------------------
def test_open_alert_returns_none_when_already_active(db, server):
    first = alert_engine.open_alert(
        db, server_id=server.id, alert_type=AlertType.DISK_HIGH, message="first"
    )
    second = alert_engine.open_alert(
        db, server_id=server.id, alert_type=AlertType.DISK_HIGH, message="second"
    )
    db.commit()
    assert first is not None
    assert second is None
    assert first.message == "second"  # refreshed in place


def test_resolve_alert_is_a_noop_when_nothing_is_active(db, server):
    assert alert_engine.resolve_alert(db, server.id, AlertType.DISK_HIGH) is None


def test_alerts_are_isolated_per_server(db, server, second_server):
    metric_service.ingest_report(db, server, make_report(memory_percent=99))
    db.commit()
    assert active_alerts(db, second_server.id) == []


@pytest.mark.parametrize(
    ("alert_type", "field", "value"),
    [
        (AlertType.MEMORY_HIGH, "memory_percent", 99),
        (AlertType.DISK_HIGH, "disk_percent", 99),
    ],
)
def test_reopening_after_resolution_creates_a_new_alert(db, server, alert_type, field, value):
    metric_service.ingest_report(db, server, make_report(**{field: value}))
    db.commit()
    metric_service.ingest_report(db, server, make_report(**{field: 1}))
    db.commit()
    metric_service.ingest_report(db, server, make_report(**{field: value}))
    db.commit()

    all_alerts = db.query(Alert).filter(Alert.alert_type == alert_type).all()
    assert len(all_alerts) == 2
    assert len(active_alerts(db, server.id, alert_type)) == 1


def test_ingest_does_not_leak_metrics_between_servers(db, server, second_server):
    metric_service.ingest_report(db, server, make_report())
    db.commit()
    assert db.query(Metric).filter(Metric.server_id == second_server.id).count() == 0
    assert db.query(ServiceStatus).filter(ServiceStatus.server_id == second_server.id).count() == 0
