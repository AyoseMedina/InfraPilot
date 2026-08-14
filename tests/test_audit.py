"""Audit trail coverage for the administrative actions listed in the README."""

from __future__ import annotations

from api.models import AuditResult
from api.services import audit_service


def actions(client, headers, **params):
    body = client.get("/api/v1/audit", headers=headers, params=params).json()
    return [entry["action"] for entry in body["items"]], body


def test_server_lifecycle_is_audited(client, admin_headers):
    created = client.post(
        "/api/v1/servers", headers=admin_headers, json={"hostname": "srv-audit-01"}
    ).json()
    client.patch(
        f"/api/v1/servers/{created['id']}", headers=admin_headers, json={"environment": "lab"}
    )
    client.delete(f"/api/v1/servers/{created['id']}", headers=admin_headers)

    logged, _ = actions(client, admin_headers)
    assert {"create_server", "update_server", "delete_server"} <= set(logged)


def test_audit_entry_shape(client, admin_headers):
    client.post("/api/v1/servers", headers=admin_headers, json={"hostname": "srv-shape-01"})
    _, body = actions(client, admin_headers, action="create_server")
    entry = body["items"][0]
    assert entry["username"] == "admin"
    assert entry["target"] == "srv-shape-01"
    assert entry["result"] == "success"
    assert entry["created_at"].endswith("Z")
    assert entry["ip_address"]


def test_user_management_is_audited(client, admin_headers, viewer_user):
    client.patch(
        f"/api/v1/users/{viewer_user.id}", headers=admin_headers, json={"role": "operator"}
    )
    client.delete(f"/api/v1/users/{viewer_user.id}", headers=admin_headers)
    logged, _ = actions(client, admin_headers)
    assert {"update_user", "delete_user"} <= set(logged)


def test_token_lifecycle_is_audited(client, admin_headers, server):
    token = client.post(
        f"/api/v1/servers/{server.id}/tokens", headers=admin_headers, json={"name": "audit"}
    ).json()
    client.delete(
        f"/api/v1/servers/{server.id}/tokens/{token['id']}", headers=admin_headers
    )
    logged, _ = actions(client, admin_headers)
    assert {"create_agent_token", "revoke_agent_token"} <= set(logged)


def test_plaintext_tokens_never_reach_the_audit_log(client, admin_headers, server):
    token = client.post(
        f"/api/v1/servers/{server.id}/tokens", headers=admin_headers, json={"name": "secret"}
    ).json()
    _, body = actions(client, admin_headers, action="create_agent_token")
    serialised = str(body)
    assert token["token"] not in serialised
    assert token["token_prefix"] in serialised


def test_filter_by_username(client, admin_headers, operator_headers, server):
    task = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={"name": "disk", "task_key": "check_disk_space", "server_id": server.id},
    ).json()
    client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )

    _, body = actions(client, admin_headers, username="operator")
    assert body["total"] >= 1
    assert {entry["username"] for entry in body["items"]} == {"operator"}


def test_audit_pagination_and_ordering(client, admin_headers):
    for index in range(5):
        client.post(
            "/api/v1/servers", headers=admin_headers, json={"hostname": f"srv-page-{index}"}
        )
    body = client.get(
        "/api/v1/audit", headers=admin_headers, params={"limit": 2, "action": "create_server"}
    ).json()
    assert body["total"] == 5
    assert len(body["items"]) == 2
    # Newest first.
    assert body["items"][0]["target"] == "srv-page-4"


def test_record_helper_supports_deferred_commits(db):
    entry = audit_service.record(
        db,
        username="tester",
        action="custom_action",
        target="thing",
        result=AuditResult.FAILURE,
        details={"why": "because"},
        commit=False,
    )
    assert entry.id is not None
    db.commit()

    logs, total = audit_service.list_logs(db, action="custom_action")
    assert total == 1
    assert logs[0].result == AuditResult.FAILURE
    assert logs[0].details == {"why": "because"}
