"""User management endpoints."""

from __future__ import annotations

from api.models import Role
from api.services import user_service
from tests.conftest import TEST_PASSWORD


def test_create_and_list_users(client, admin_headers):
    response = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "operator1",
            "email": "op@example.com",
            "role": "operator",
            "password": TEST_PASSWORD,
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "operator"

    listing = client.get("/api/v1/users", headers=admin_headers).json()
    assert {user["username"] for user in listing["items"]} == {"admin", "operator1"}


def test_duplicate_username_is_rejected(client, admin_headers):
    payload = {"username": "dup", "password": TEST_PASSWORD, "role": "viewer"}
    assert client.post("/api/v1/users", headers=admin_headers, json=payload).status_code == 201
    assert client.post("/api/v1/users", headers=admin_headers, json=payload).status_code == 409


def test_password_policy_is_enforced(client, admin_headers):
    response = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"username": "weak", "password": "short", "role": "viewer"},
    )
    assert response.status_code == 422


def test_username_pattern_is_enforced(client, admin_headers):
    response = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"username": "bad user!", "password": TEST_PASSWORD},
    )
    assert response.status_code == 422


def test_update_user_password(client, admin_headers, viewer_user):
    response = client.patch(
        f"/api/v1/users/{viewer_user.id}",
        headers=admin_headers,
        json={"password": "BrandNewPass1!"},
    )
    assert response.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "viewer", "password": "BrandNewPass1!"},
        ).status_code
        == 200
    )


def test_delete_user(client, admin_headers, viewer_user):
    assert (
        client.delete(f"/api/v1/users/{viewer_user.id}", headers=admin_headers).status_code
        == 204
    )
    assert client.get(f"/api/v1/users/{viewer_user.id}", headers=admin_headers).status_code == 404


def test_cannot_delete_yourself(client, admin_headers, admin_user):
    response = client.delete(f"/api/v1/users/{admin_user.id}", headers=admin_headers)
    assert response.status_code == 400


def test_cannot_demote_the_last_admin(client, admin_headers, admin_user, db):
    other = user_service.create_user(
        db, username="admin2", password=TEST_PASSWORD, role=Role.ADMIN
    )
    # Two admins: demoting one is allowed.
    assert (
        client.patch(
            f"/api/v1/users/{other.id}", headers=admin_headers, json={"role": "viewer"}
        ).status_code
        == 200
    )
    # Only one admin left: it cannot be demoted.
    assert (
        client.patch(
            f"/api/v1/users/{admin_user.id}", headers=admin_headers, json={"role": "viewer"}
        ).status_code
        == 400
    )


def test_cannot_deactivate_the_last_admin(client, admin_headers, admin_user):
    response = client.patch(
        f"/api/v1/users/{admin_user.id}", headers=admin_headers, json={"is_active": False}
    )
    assert response.status_code == 400


def test_bootstrap_admin_only_runs_once(db, monkeypatch):
    from api.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "bootstrap_admin", True)
    first = user_service.bootstrap_admin(db)
    assert first is not None
    assert first.role == Role.ADMIN
    assert user_service.bootstrap_admin(db) is None
