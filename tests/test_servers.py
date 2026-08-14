"""Server inventory endpoints and status aggregation."""

from __future__ import annotations

from datetime import timedelta

import pytest

from api.models import ServerStatus
from api.services import server_service
from api.services.server_service import ServerAlreadyExists
from api.utils import utcnow


def test_create_server(client, admin_headers):
    response = client.post(
        "/api/v1/servers",
        headers=admin_headers,
        json={"hostname": "srv-app-02", "os": "Ubuntu 24.04", "environment": "staging"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["hostname"] == "srv-app-02"
    assert body["environment"] == "staging"
    assert body["last_seen_at"] is None


def test_duplicate_hostname_is_rejected(client, admin_headers, server):
    response = client.post(
        "/api/v1/servers", headers=admin_headers, json={"hostname": server.hostname}
    )
    assert response.status_code == 409


def test_duplicate_hostname_is_case_insensitive(db, server):
    with pytest.raises(ServerAlreadyExists):
        server_service.create_server(db, {"hostname": server.hostname.upper()})


def test_invalid_hostname_is_rejected(client, admin_headers):
    response = client.post(
        "/api/v1/servers", headers=admin_headers, json={"hostname": "bad host name"}
    )
    assert response.status_code == 422


def test_get_server_includes_live_status(client, viewer_headers, server):
    response = client.get(f"/api/v1/servers/{server.id}", headers=viewer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unknown"  # never reported
    assert body["last_seen_human"] == "never"
    assert body["active_alerts"] == 0


def test_missing_server_returns_404(client, viewer_headers):
    assert client.get("/api/v1/servers/999", headers=viewer_headers).status_code == 404


def test_update_server(client, admin_headers, server):
    response = client.patch(
        f"/api/v1/servers/{server.id}",
        headers=admin_headers,
        json={"display_name": "Renamed", "environment": "lab"},
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Renamed"
    assert response.json()["environment"] == "lab"


def test_delete_server_cascades(client, admin_headers, db, server, agent_headers):
    client.post(
        "/api/v1/agent/report",
        headers=agent_headers,
        json={
            "hostname": server.hostname,
            "cpu_percent": 10,
            "memory_percent": 20,
            "disk_percent": 30,
            "services": [{"name": "nginx", "state": "running"}],
        },
    )
    server_id = server.id
    assert client.delete(f"/api/v1/servers/{server_id}", headers=admin_headers).status_code == 204

    from sqlalchemy import func, select

    from api.models import AgentToken, Metric, ServiceStatus

    db.expire_all()
    for model in (Metric, ServiceStatus, AgentToken):
        remaining = db.scalar(
            select(func.count(model.id)).where(model.server_id == server_id)
        )
        assert remaining == 0, model.__name__


def test_filter_by_environment(client, admin_headers, viewer_headers, server, second_server):
    client.patch(
        f"/api/v1/servers/{second_server.id}", headers=admin_headers, json={"environment": "lab"}
    )
    response = client.get(
        "/api/v1/servers", headers=viewer_headers, params={"environment": "lab"}
    )
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["hostname"] == second_server.hostname


def test_pagination(client, viewer_headers, server, second_server):
    response = client.get("/api/v1/servers", headers=viewer_headers, params={"limit": 1})
    body = response.json()
    assert body["total"] == 2
    assert len(body["items"]) == 1
    assert body["limit"] == 1

    page_two = client.get(
        "/api/v1/servers", headers=viewer_headers, params={"limit": 1, "offset": 1}
    ).json()
    assert page_two["items"][0]["hostname"] != body["items"][0]["hostname"]


def test_status_is_online_right_after_a_report(db, server):
    server.last_seen_at = utcnow()
    assert server_service.compute_status(server) == ServerStatus.ONLINE


def test_status_becomes_offline_after_the_grace_period(db, server):
    server.last_seen_at = utcnow() - timedelta(seconds=600)
    assert server_service.compute_status(server) == ServerStatus.OFFLINE


def test_status_reflects_active_alerts(db, server):
    server.last_seen_at = utcnow()
    assert (
        server_service.compute_status(server, has_warning_alert=True) == ServerStatus.WARNING
    )
    assert (
        server_service.compute_status(server, has_critical_alert=True) == ServerStatus.CRITICAL
    )


def test_inactive_server_status_is_unknown(db, server):
    server.last_seen_at = utcnow()
    server.is_active = False
    assert server_service.compute_status(server) == ServerStatus.UNKNOWN


# ---------------------------------------------------------------------------
# Agent tokens
# ---------------------------------------------------------------------------
def test_agent_token_is_returned_once_and_stored_hashed(client, admin_headers, db, server):
    response = client.post(
        f"/api/v1/servers/{server.id}/tokens", headers=admin_headers, json={"name": "prod"}
    )
    assert response.status_code == 201
    body = response.json()
    plaintext = body["token"]
    assert plaintext and body["token_prefix"] == plaintext[:8]

    listing = client.get(f"/api/v1/servers/{server.id}/tokens", headers=admin_headers).json()
    assert "token" not in listing[0]

    from api.models import AgentToken

    stored = db.get(AgentToken, body["id"])
    assert stored.token_hash != plaintext
    assert len(stored.token_hash) == 64


def test_revoked_token_is_rejected(client, admin_headers, db, server):
    created = client.post(
        f"/api/v1/servers/{server.id}/tokens", headers=admin_headers, json={"name": "temp"}
    ).json()
    headers = {"X-Agent-Token": created["token"]}
    payload = {
        "hostname": server.hostname,
        "cpu_percent": 1,
        "memory_percent": 2,
        "disk_percent": 3,
    }
    assert client.post("/api/v1/agent/report", headers=headers, json=payload).status_code == 200

    assert (
        client.delete(
            f"/api/v1/servers/{server.id}/tokens/{created['id']}", headers=admin_headers
        ).status_code
        == 204
    )
    assert client.post("/api/v1/agent/report", headers=headers, json=payload).status_code == 401
