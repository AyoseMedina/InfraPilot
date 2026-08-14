"""Dashboard aggregation, alert listing and the maintenance cycle."""

from __future__ import annotations

from datetime import timedelta

from api.models import AlertStatus, EndpointCheck
from api.services.scheduler import run_maintenance_cycle
from api.utils import utcnow


def report(client, agent_headers, hostname, **overrides):
    payload = {
        "hostname": hostname,
        "cpu_percent": 10,
        "memory_percent": 20,
        "disk_percent": 30,
        "uptime_seconds": 3600,
    }
    payload.update(overrides)
    return client.post("/api/v1/agent/report", headers=agent_headers, json=payload)


def test_empty_overview(client, viewer_headers):
    body = client.get("/api/v1/dashboard/overview", headers=viewer_headers).json()
    assert body["counters"]["servers_total"] == 0
    assert body["servers"] == []
    assert body["recent_alerts"] == []


def test_overview_reflects_reported_state(client, viewer_headers, agent_headers, server):
    report(
        client,
        agent_headers,
        server.hostname,
        cpu_percent=28,
        memory_percent=61,
        disk_percent=68,
        services=[
            {"name": "sqlserver", "state": "running"},
            {"name": "backup", "state": "stopped"},
        ],
    )

    body = client.get("/api/v1/dashboard/overview", headers=viewer_headers).json()
    counters = body["counters"]
    assert counters["servers_total"] == 1
    assert counters["servers_critical"] == 1  # the stopped critical service
    assert counters["services_down"] == 1
    assert counters["alerts_active"] == 1

    summary = body["servers"][0]
    assert summary["hostname"] == server.hostname
    assert summary["cpu_percent"] == 28
    assert summary["memory_percent"] == 61
    assert summary["services_total"] == 2
    assert summary["services_running"] == 1
    assert summary["uptime_human"] == "1h 0m"
    assert "seconds ago" in summary["last_seen_human"]

    assert body["recent_alerts"][0]["hostname"] == server.hostname
    assert body["recent_alerts"][0]["alert_type"] == "service_down"


def test_overview_counts_offline_servers(client, viewer_headers, db, server, second_server):
    server.last_seen_at = utcnow()
    second_server.last_seen_at = utcnow() - timedelta(hours=1)
    db.commit()

    counters = client.get("/api/v1/dashboard/overview", headers=viewer_headers).json()[
        "counters"
    ]
    assert counters["servers_online"] == 1
    assert counters["servers_offline"] == 1


def test_overview_counts_pending_executions(
    client, viewer_headers, admin_headers, operator_headers, server
):
    task = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={"name": "disk", "task_key": "check_disk_space", "server_id": server.id},
    ).json()
    client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )

    counters = client.get("/api/v1/dashboard/overview", headers=viewer_headers).json()[
        "counters"
    ]
    assert counters["executions_pending"] == 1


def test_recent_alerts_limit(client, viewer_headers, agent_headers, server):
    report(
        client,
        agent_headers,
        server.hostname,
        memory_percent=99,
        disk_percent=99,
        services=[{"name": "nginx", "state": "stopped"}],
    )
    body = client.get(
        "/api/v1/dashboard/overview", headers=viewer_headers, params={"recent_alerts": 2}
    ).json()
    assert body["counters"]["alerts_active"] == 3
    assert len(body["recent_alerts"]) == 2


# ---------------------------------------------------------------------------
# Alerts API
# ---------------------------------------------------------------------------
def test_list_and_filter_alerts(client, viewer_headers, agent_headers, server):
    report(client, agent_headers, server.hostname, memory_percent=99, disk_percent=99)

    everything = client.get("/api/v1/alerts", headers=viewer_headers).json()
    assert everything["total"] == 2

    memory_only = client.get(
        "/api/v1/alerts", headers=viewer_headers, params={"alert_type": "memory_high"}
    ).json()
    assert memory_only["total"] == 1
    assert memory_only["items"][0]["hostname"] == server.hostname


def test_resolve_an_alert_manually(client, viewer_headers, operator_headers, agent_headers, server):
    report(client, agent_headers, server.hostname, disk_percent=99)
    alert_id = client.get("/api/v1/alerts", headers=viewer_headers).json()["items"][0]["id"]

    resolved = client.post(f"/api/v1/alerts/{alert_id}/resolve", headers=operator_headers)
    assert resolved.status_code == 200
    assert resolved.json()["status"] == AlertStatus.RESOLVED.value

    assert (
        client.post(f"/api/v1/alerts/{alert_id}/resolve", headers=operator_headers).status_code
        == 409
    )


def test_viewers_cannot_resolve_alerts(client, viewer_headers, agent_headers, server):
    report(client, agent_headers, server.hostname, disk_percent=99)
    alert_id = client.get("/api/v1/alerts", headers=viewer_headers).json()["items"][0]["id"]
    assert (
        client.post(f"/api/v1/alerts/{alert_id}/resolve", headers=viewer_headers).status_code
        == 403
    )


def test_thresholds_are_exposed(client, viewer_headers):
    body = client.get("/api/v1/alerts/thresholds", headers=viewer_headers).json()
    assert body["cpu_threshold"] == 90.0
    assert body["disk_threshold"] == 85.0
    assert body["cpu_sustained_minutes"] == 5


def test_unknown_alert_returns_404(client, viewer_headers):
    assert client.get("/api/v1/alerts/999", headers=viewer_headers).status_code == 404


# ---------------------------------------------------------------------------
# Maintenance cycle
# ---------------------------------------------------------------------------
def test_maintenance_cycle_detects_offline_servers(db, server):
    outcome = run_maintenance_cycle(db)
    assert outcome["offline_alerts_opened"] == 1
    assert outcome["checks_run"] == 0

    # Running it again must not duplicate the alert.
    assert run_maintenance_cycle(db)["offline_alerts_opened"] == 0


def test_maintenance_cycle_runs_checks(db, server):
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    db.add(
        EndpointCheck(
            server_id=server.id,
            name="down",
            target=f"http://127.0.0.1:{port}/",
            timeout_seconds=2,
        )
    )
    db.commit()

    outcome = run_maintenance_cycle(db)
    assert outcome["checks_run"] == 1
    assert outcome["check_alerts_opened"] == 1


def test_maintenance_endpoint_is_admin_only(client, admin_headers, viewer_headers, server):
    assert client.post("/api/v1/dashboard/maintenance", headers=viewer_headers).status_code == 403
    response = client.post("/api/v1/dashboard/maintenance", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["offline_alerts_opened"] == 1
