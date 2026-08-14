"""The permission matrix documented in the README is enforced."""

from __future__ import annotations

import pytest

from tests.conftest import TEST_PASSWORD


@pytest.fixture
def all_headers(admin_headers, operator_headers, viewer_headers):
    return {
        "admin": admin_headers,
        "operator": operator_headers,
        "viewer": viewer_headers,
    }


@pytest.mark.parametrize("role", ["admin", "operator", "viewer"])
def test_every_role_can_view_servers(client, all_headers, server, role):
    response = client.get("/api/v1/servers", headers=all_headers[role])
    assert response.status_code == 200
    assert response.json()["total"] == 1


@pytest.mark.parametrize("role", ["admin", "operator", "viewer"])
def test_every_role_can_view_metrics(client, all_headers, server, role):
    response = client.get(f"/api/v1/servers/{server.id}/metrics", headers=all_headers[role])
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 201), ("operator", 403), ("viewer", 403)]
)
def test_only_admins_can_add_servers(client, all_headers, role, expected):
    response = client.post(
        "/api/v1/servers", headers=all_headers[role], json={"hostname": f"new-{role}"}
    )
    assert response.status_code == expected


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 204), ("operator", 403), ("viewer", 403)]
)
def test_only_admins_can_delete_servers(client, all_headers, server, role, expected):
    response = client.delete(f"/api/v1/servers/{server.id}", headers=all_headers[role])
    assert response.status_code == expected


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 200), ("operator", 403), ("viewer", 403)]
)
def test_only_admins_can_manage_users(client, all_headers, role, expected):
    assert client.get("/api/v1/users", headers=all_headers[role]).status_code == expected


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 202), ("operator", 202), ("viewer", 403)]
)
def test_operators_and_admins_can_run_automation(
    client, all_headers, admin_headers, server, role, expected
):
    task = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={
            "name": "Restart nginx",
            "task_key": "restart_service",
            "server_id": server.id,
            "parameters": {"service": "nginx"},
        },
    ).json()

    response = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=all_headers[role], json={}
    )
    assert response.status_code == expected


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 200), ("operator", 403), ("viewer", 403)]
)
def test_only_admins_can_read_the_audit_log(client, all_headers, role, expected):
    assert client.get("/api/v1/audit", headers=all_headers[role]).status_code == expected


@pytest.mark.parametrize(
    ("role", "expected"), [("admin", 201), ("operator", 403), ("viewer", 403)]
)
def test_only_admins_can_issue_agent_tokens(client, all_headers, server, role, expected):
    response = client.post(
        f"/api/v1/servers/{server.id}/tokens",
        headers=all_headers[role],
        json={"name": role},
    )
    assert response.status_code == expected


def test_role_change_takes_effect_on_the_next_request(client, db, admin_headers, viewer_user):
    """A promoted user gains privileges without the token being reissued."""
    login = client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": TEST_PASSWORD}
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get("/api/v1/users", headers=headers).status_code == 403

    client.patch(
        f"/api/v1/users/{viewer_user.id}", headers=admin_headers, json={"role": "admin"}
    )
    assert client.get("/api/v1/users", headers=headers).status_code == 200


def test_deactivated_user_token_stops_working(client, db, admin_headers, viewer_user):
    login = client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": TEST_PASSWORD}
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    client.patch(
        f"/api/v1/users/{viewer_user.id}", headers=admin_headers, json={"is_active": False}
    )
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
