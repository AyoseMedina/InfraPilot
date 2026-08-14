"""Configuration, helpers, middleware and the background scheduler."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.config import build_settings, get_settings
from api.middleware import RateLimitMiddleware
from api.services.scheduler import BackgroundScheduler
from api.utils import (
    as_naive_utc,
    format_uptime,
    humanize_seconds,
    iso_utc,
    seconds_since,
    utcnow,
)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("INFRAPILOT_CPU_THRESHOLD", "75.5")
    monkeypatch.setenv("INFRAPILOT_DEBUG", "yes")
    monkeypatch.setenv("INFRAPILOT_CORS_ORIGINS", "http://a.test, http://b.test")
    settings = build_settings()
    assert settings.cpu_threshold == 75.5
    assert settings.debug is True
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_invalid_numeric_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("INFRAPILOT_CPU_THRESHOLD", "not-a-number")
    monkeypatch.setenv("INFRAPILOT_ACCESS_TOKEN_MINUTES", "")
    settings = build_settings()
    assert settings.cpu_threshold == 90.0
    assert settings.access_token_expire_minutes == 30


def test_is_sqlite_helper():
    assert get_settings().is_sqlite is True


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------
def test_utcnow_is_naive_utc():
    now = utcnow()
    assert now.tzinfo is None
    assert abs((datetime.now(UTC).replace(tzinfo=None) - now).total_seconds()) < 5


def test_as_naive_utc_converts_aware_datetimes():
    aware = datetime(2026, 8, 14, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    assert as_naive_utc(aware) == datetime(2026, 8, 14, 10, 0)


def test_iso_utc_always_ends_in_z():
    assert iso_utc(datetime(2026, 8, 14, 10, 21, 32)) == "2026-08-14T10:21:32Z"


def test_seconds_since():
    assert seconds_since(None) is None
    assert seconds_since(utcnow() - timedelta(seconds=30)) == pytest.approx(30, abs=2)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (None, "never"),
        (20, "20 seconds ago"),
        (120, "2 minutes ago"),
        (7200, "2 hours ago"),
        (172800, "2 days ago"),
        (-5, "0 seconds ago"),
    ],
)
def test_humanize_seconds(seconds, expected):
    assert humanize_seconds(seconds) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(None, "unknown"), (0, "0m"), (300, "5m"), (3900, "1h 5m"), (843920, "9d 18h 25m")],
)
def test_format_uptime(seconds, expected):
    assert format_uptime(seconds) == expected


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------
@pytest.fixture
def limited_client():
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests=3, window_seconds=60)

    @app.get("/ping")
    def ping():
        return {"pong": True}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return TestClient(app)


def test_requests_are_allowed_up_to_the_limit(limited_client):
    for _ in range(3):
        assert limited_client.get("/ping").status_code == 200


def test_requests_beyond_the_limit_are_rejected(limited_client):
    for _ in range(3):
        limited_client.get("/ping")
    response = limited_client.get("/ping")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) >= 1
    assert "Rate limit" in response.json()["detail"]


def test_health_is_never_rate_limited(limited_client):
    for _ in range(10):
        assert limited_client.get("/health").status_code == 200


def test_clients_are_bucketed_separately(limited_client):
    for _ in range(3):
        limited_client.get("/ping", headers={"Authorization": "Bearer token-one"})
    assert (
        limited_client.get("/ping", headers={"Authorization": "Bearer token-one"}).status_code
        == 429
    )
    assert (
        limited_client.get("/ping", headers={"Authorization": "Bearer token-two"}).status_code
        == 200
    )


def test_agents_are_bucketed_by_their_token(limited_client):
    for _ in range(3):
        limited_client.get("/ping", headers={"X-Agent-Token": "agent-alpha-token"})
    assert (
        limited_client.get("/ping", headers={"X-Agent-Token": "agent-alpha-token"}).status_code
        == 429
    )
    assert (
        limited_client.get("/ping", headers={"X-Agent-Token": "agent-beta-token"}).status_code
        == 200
    )


def test_process_time_header_is_added(client):
    response = client.get("/health")
    assert float(response.headers["X-Process-Time-Ms"]) >= 0


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------
def test_scheduler_starts_and_stops():
    async def scenario():
        scheduler = BackgroundScheduler(interval_seconds=60)
        assert not scheduler.running
        scheduler.start()
        assert scheduler.running
        await asyncio.sleep(0)
        await scheduler.stop()
        assert not scheduler.running

    asyncio.run(scenario())


def test_starting_twice_is_a_noop():
    async def scenario():
        scheduler = BackgroundScheduler(interval_seconds=60)
        scheduler.start()
        first = scheduler._task
        scheduler.start()
        assert scheduler._task is first
        await scheduler.stop()

    asyncio.run(scenario())


def test_scheduler_is_disabled_during_tests(app):
    with TestClient(app) as test_client:
        test_client.get("/health")
        assert app.state.scheduler is None


# ---------------------------------------------------------------------------
# OpenAPI surface
# ---------------------------------------------------------------------------
def test_documented_endpoints_exist(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/servers",
        "/api/v1/servers/{server_id}",
        "/api/v1/servers/{server_id}/metrics",
        "/api/v1/servers/{server_id}/services",
        "/api/v1/alerts",
        "/api/v1/automation/tasks",
        "/api/v1/automation/tasks/{task_id}/execute",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
    ):
        assert path in paths, path


def test_docs_are_served(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_dashboard_index_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "InfraPilot" in response.text
