"""Shared pytest fixtures.

Every test runs against an in-memory SQLite database with a fresh schema, the
background scheduler disabled and rate limiting turned off.
"""

from __future__ import annotations

import os

# The environment must be configured before anything imports api.config.
# CI also runs the whole suite against PostgreSQL by setting
# INFRAPILOT_TEST_DATABASE_URL; locally it defaults to in-memory SQLite.
os.environ.update(
    {
        "INFRAPILOT_TESTING": "1",
        "INFRAPILOT_ENV": "test",
        "INFRAPILOT_DATABASE_URL": os.environ.get(
            "INFRAPILOT_TEST_DATABASE_URL", "sqlite://"
        ),
        "INFRAPILOT_JWT_SECRET": "test-secret-key",
        "INFRAPILOT_BOOTSTRAP_ADMIN": "0",
        "INFRAPILOT_SCHEDULER_ENABLED": "0",
        "INFRAPILOT_RATE_LIMIT_ENABLED": "0",
        "INFRAPILOT_CPU_SUSTAINED_MINUTES": "5",
        "INFRAPILOT_OFFLINE_AFTER_SECONDS": "120",
    }
)

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from api.config import get_settings, reload_settings  # noqa: E402
from api.database import drop_db, get_session_factory, init_db, reset_engine  # noqa: E402
from api.main import create_app  # noqa: E402
from api.models import Role, Server  # noqa: E402
from api.services import server_service, user_service  # noqa: E402

TEST_PASSWORD = "Sup3rSecret!"


@pytest.fixture(scope="session", autouse=True)
def _settings():
    reload_settings()
    yield get_settings()
    reset_engine()


@pytest.fixture(autouse=True)
def _fresh_schema(_settings) -> Iterator[None]:
    drop_db()
    init_db()
    yield
    drop_db()


@pytest.fixture
def db() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def app(_settings):
    return create_app(_settings)


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Users and authentication
# ---------------------------------------------------------------------------
@pytest.fixture
def admin_user(db: Session):
    return user_service.create_user(
        db, username="admin", password=TEST_PASSWORD, role=Role.ADMIN,
        email="admin@example.com",
    )


@pytest.fixture
def operator_user(db: Session):
    return user_service.create_user(
        db, username="operator", password=TEST_PASSWORD, role=Role.OPERATOR
    )


@pytest.fixture
def viewer_user(db: Session):
    return user_service.create_user(
        db, username="viewer", password=TEST_PASSWORD, role=Role.VIEWER
    )


def login(client: TestClient, username: str, password: str = TEST_PASSWORD) -> str:
    response = client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client: TestClient, admin_user) -> dict[str, str]:
    return auth_header(login(client, admin_user.username))


@pytest.fixture
def operator_headers(client: TestClient, operator_user) -> dict[str, str]:
    return auth_header(login(client, operator_user.username))


@pytest.fixture
def viewer_headers(client: TestClient, viewer_user) -> dict[str, str]:
    return auth_header(login(client, viewer_user.username))


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------
@pytest.fixture
def server(db: Session) -> Server:
    return server_service.create_server(
        db,
        {
            "hostname": "srv-web-01",
            "display_name": "Web frontend",
            "os": "Debian 13",
            "ip_address": "10.0.0.10",
            "environment": "production",
        },
    )


@pytest.fixture
def second_server(db: Session) -> Server:
    return server_service.create_server(
        db, {"hostname": "srv-sql-01", "os": "Windows Server 2022"}
    )


@pytest.fixture
def agent_token(db: Session, server: Server) -> str:
    _, plaintext = server_service.issue_agent_token(db, server, "test-agent")
    return plaintext


@pytest.fixture
def agent_headers(agent_token: str) -> dict[str, str]:
    return {"X-Agent-Token": agent_token}
