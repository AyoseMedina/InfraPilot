"""The endpoints agents talk to: report ingestion and the job queue."""

from __future__ import annotations

from api.models import Metric, ServiceState, ServiceStatus
from api.services import metric_service

REPORT = {
    "hostname": "srv-web-01",
    "os": "Debian 13",
    "ip_address": "10.0.0.10",
    "agent_version": "0.5.0",
    "cpu_percent": 12.4,
    "memory_percent": 37.2,
    "disk_percent": 42.8,
    "uptime_seconds": 843920,
    "services": [
        {"name": "nginx", "state": "running"},
        {"name": "docker", "state": "running"},
    ],
}


def test_report_requires_a_token(client):
    assert client.post("/api/v1/agent/report", json=REPORT).status_code == 401


def test_report_rejects_an_unknown_token(client):
    response = client.post(
        "/api/v1/agent/report", headers={"X-Agent-Token": "nope"}, json=REPORT
    )
    assert response.status_code == 401


def test_report_is_stored(client, agent_headers, db, server):
    response = client.post("/api/v1/agent/report", headers=agent_headers, json=REPORT)
    assert response.status_code == 200
    body = response.json()
    assert body["server_id"] == server.id
    assert body["accepted_services"] == 2
    assert body["pending_jobs"] == 0

    db.expire_all()
    metric = db.get(Metric, body["metric_id"])
    assert metric.cpu_percent == 12.4
    assert metric.agent_version == "0.5.0"
    assert db.get(type(server), server.id).last_seen_at is not None


def test_report_updates_os_and_ip(client, agent_headers, db, server):
    payload = {**REPORT, "os": "Debian 14", "ip_address": "10.0.0.99"}
    client.post("/api/v1/agent/report", headers=agent_headers, json=payload)
    db.expire_all()
    refreshed = db.get(type(server), server.id)
    assert refreshed.os == "Debian 14"
    assert refreshed.ip_address == "10.0.0.99"


def test_report_hostname_must_match_the_token(client, agent_headers):
    response = client.post(
        "/api/v1/agent/report", headers=agent_headers, json={**REPORT, "hostname": "other"}
    )
    assert response.status_code == 403


def test_report_validates_ranges(client, agent_headers):
    response = client.post(
        "/api/v1/agent/report", headers=agent_headers, json={**REPORT, "cpu_percent": 140}
    )
    assert response.status_code == 422


def test_services_are_upserted_not_duplicated(client, agent_headers, db, server):
    client.post("/api/v1/agent/report", headers=agent_headers, json=REPORT)
    stopped = {
        **REPORT,
        "services": [
            {"name": "nginx", "state": "stopped"},
            {"name": "docker", "state": "running"},
        ],
    }
    client.post("/api/v1/agent/report", headers=agent_headers, json=stopped)

    db.expire_all()
    rows = db.query(ServiceStatus).filter(ServiceStatus.server_id == server.id).all()
    assert len(rows) == 2
    assert {row.name: row.state for row in rows}["nginx"] == ServiceState.STOPPED


def test_metric_history_and_stats(client, agent_headers, viewer_headers, server):
    for cpu in (10, 20, 60):
        client.post(
            "/api/v1/agent/report", headers=agent_headers, json={**REPORT, "cpu_percent": cpu}
        )

    history = client.get(
        f"/api/v1/servers/{server.id}/metrics", headers=viewer_headers
    ).json()
    assert history["total"] == 3
    assert history["items"][0]["cpu_percent"] == 60  # newest first

    stats = client.get(
        f"/api/v1/servers/{server.id}/metrics/stats",
        headers=viewer_headers,
        params={"window_minutes": 60},
    ).json()
    assert stats["samples"] == 3
    assert stats["cpu_max"] == 60
    assert stats["cpu_avg"] == 30


def test_metric_stats_with_no_samples(client, viewer_headers, server):
    stats = client.get(
        f"/api/v1/servers/{server.id}/metrics/stats", headers=viewer_headers
    ).json()
    assert stats["samples"] == 0
    assert stats["cpu_avg"] is None


def test_services_endpoint_lists_current_state(client, agent_headers, viewer_headers, server):
    client.post("/api/v1/agent/report", headers=agent_headers, json=REPORT)
    services = client.get(
        f"/api/v1/servers/{server.id}/services", headers=viewer_headers
    ).json()
    assert [item["name"] for item in services] == ["docker", "nginx"]
    assert all(item["state"] == "running" for item in services)


def test_purge_old_metrics(db, server):
    from datetime import timedelta

    from api.schemas.metric import MetricCreate
    from api.utils import utcnow

    metric = metric_service.record_metric(
        db, server, MetricCreate(cpu_percent=1, memory_percent=1, disk_percent=1)
    )
    metric.timestamp = utcnow() - timedelta(days=90)
    db.commit()

    assert metric_service.purge_old_metrics(db, retention_days=30) == 1
    db.commit()
    assert db.query(Metric).count() == 0


def test_purge_is_disabled_when_retention_is_zero(db, server):
    from api.schemas.metric import MetricCreate

    metric_service.record_metric(
        db, server, MetricCreate(cpu_percent=1, memory_percent=1, disk_percent=1)
    )
    db.commit()
    assert metric_service.purge_old_metrics(db, retention_days=0) == 0
    assert db.query(Metric).count() == 1
