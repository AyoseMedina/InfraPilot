"""Authentication endpoints."""

from __future__ import annotations

from tests.conftest import TEST_PASSWORD, auth_header, login


def test_health_needs_no_authentication(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_login_returns_a_token_pair(client, admin_user):
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "admin"
    assert body["expires_in"] > 0
    assert body["access_token"] and body["refresh_token"]


def test_login_with_bad_password_is_rejected(client, admin_user):
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "nope"}
    )
    assert response.status_code == 401


def test_login_is_case_insensitive_on_username(client, admin_user):
    response = client.post(
        "/api/v1/auth/login", json={"username": "ADMIN", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200


def test_inactive_user_cannot_log_in(client, db, viewer_user):
    viewer_user.is_active = False
    db.commit()
    response = client.post(
        "/api/v1/auth/login", json={"username": "viewer", "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


def test_me_returns_the_profile(client, admin_headers):
    response = client.get("/api/v1/auth/me", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "admin"
    assert body["role"] == "admin"
    assert "hashed_password" not in body
    assert body["created_at"].endswith("Z")


def test_protected_endpoint_without_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_protected_endpoint_with_garbage_token(client):
    response = client.get("/api/v1/auth/me", headers=auth_header("not-a-jwt"))
    assert response.status_code == 401


def test_refresh_issues_a_new_access_token(client, admin_user):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
    ).json()
    response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 200
    assert response.json()["username"] == "admin"


def test_access_token_cannot_be_used_to_refresh(client, admin_user):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
    ).json()
    response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )
    assert response.status_code == 401


def test_change_password(client, admin_user):
    headers = auth_header(login(client, "admin"))
    response = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": TEST_PASSWORD, "new_password": "An0therPassw0rd!"},
    )
    assert response.status_code == 200

    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "An0therPassw0rd!"},
        ).status_code
        == 200
    )


def test_change_password_requires_the_current_one(client, admin_headers):
    response = client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "wrong", "new_password": "An0therPassw0rd!"},
    )
    assert response.status_code == 400


def test_failed_login_is_audited(client, admin_headers):
    client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
    logs = client.get("/api/v1/audit", headers=admin_headers, params={"action": "login"})
    results = [entry["result"] for entry in logs.json()["items"]]
    assert "failure" in results
