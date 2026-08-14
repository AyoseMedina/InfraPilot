"""HTTP / TCP checks: primitives, persistence and the alerts they raise."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from api.models import AlertStatus, AlertType, CheckType, EndpointCheck
from api.services import check_service
from api.services.checks import http_check, tcp_check


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - required by BaseHTTPRequestHandler
        code = 500 if self.path == "/boom" else 200
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):  # silence the default stderr logging
        pass


@pytest.fixture(scope="module")
def http_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def closed_port() -> int:
    """A port nothing is listening on."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ---------------------------------------------------------------------------
# Primitives
# ---------------------------------------------------------------------------
def test_http_check_success(http_server):
    outcome = http_check(f"{http_server}/", expected_status=200, timeout=5)
    assert outcome.is_up
    assert outcome.status_code == 200
    assert outcome.latency_ms is not None
    assert outcome.error is None


def test_http_check_unexpected_status(http_server):
    outcome = http_check(f"{http_server}/boom", expected_status=200, timeout=5)
    assert not outcome.is_up
    assert outcome.status_code == 500
    assert "500" in outcome.error


def test_http_check_accepts_an_expected_error_status(http_server):
    outcome = http_check(f"{http_server}/boom", expected_status=500, timeout=5)
    assert outcome.is_up


def test_http_check_connection_refused(closed_port):
    outcome = http_check(f"http://127.0.0.1:{closed_port}/", timeout=2)
    assert not outcome.is_up
    assert outcome.error


def test_http_check_rejects_non_http_urls():
    outcome = http_check("ftp://example.com")
    assert not outcome.is_up
    assert "http://" in outcome.error


def test_tcp_check_success(http_server):
    port = int(http_server.rsplit(":", 1)[1])
    outcome = tcp_check("127.0.0.1", port, timeout=5)
    assert outcome.is_up
    assert outcome.latency_ms is not None


def test_tcp_check_on_a_closed_port(closed_port):
    outcome = tcp_check("127.0.0.1", closed_port, timeout=2)
    assert not outcome.is_up
    assert outcome.error


def test_tcp_check_validates_input():
    assert not tcp_check("", 80).is_up
    assert "port" in tcp_check("127.0.0.1", 0).error


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def test_create_and_run_an_http_check(client, admin_headers, operator_headers, server, http_server):
    created = client.post(
        f"/api/v1/servers/{server.id}/checks",
        headers=admin_headers,
        json={"name": "homepage", "check_type": "http", "target": f"{http_server}/"},
    )
    assert created.status_code == 201
    check_id = created.json()["id"]
    assert created.json()["is_up"] is None

    run = client.post(f"/api/v1/checks/{check_id}/run", headers=operator_headers)
    assert run.status_code == 200
    assert run.json()["is_up"] is True

    listing = client.get("/api/v1/checks", headers=operator_headers).json()
    assert listing[0]["is_up"] is True
    assert listing[0]["last_checked_at"] is not None


def test_tcp_check_requires_a_port(client, admin_headers, server):
    response = client.post(
        f"/api/v1/servers/{server.id}/checks",
        headers=admin_headers,
        json={"name": "sql", "check_type": "tcp", "target": "127.0.0.1"},
    )
    assert response.status_code == 422


def test_duplicate_check_name_per_server(client, admin_headers, server, http_server):
    payload = {"name": "dup", "check_type": "http", "target": f"{http_server}/"}
    assert (
        client.post(
            f"/api/v1/servers/{server.id}/checks", headers=admin_headers, json=payload
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/servers/{server.id}/checks", headers=admin_headers, json=payload
        ).status_code
        == 409
    )


def test_failing_check_opens_and_closes_an_alert(db, server, http_server, closed_port):
    check = EndpointCheck(
        server_id=server.id,
        name="api",
        check_type=CheckType.HTTP,
        target=f"http://127.0.0.1:{closed_port}/",
        timeout_seconds=2,
    )
    db.add(check)
    db.commit()

    _, evaluation = check_service.run_and_store(db, check)
    db.commit()
    assert len(evaluation.opened) == 1
    assert evaluation.opened[0].alert_type == AlertType.HTTP_DOWN
    assert evaluation.opened[0].subject == "api"
    assert check.is_up is False

    check.target = f"{http_server}/"
    db.commit()
    _, evaluation = check_service.run_and_store(db, check)
    db.commit()
    assert len(evaluation.resolved) == 1
    assert evaluation.resolved[0].status == AlertStatus.RESOLVED


def test_tcp_check_alert_uses_its_own_type(db, server, closed_port):
    check = EndpointCheck(
        server_id=server.id,
        name="db",
        check_type=CheckType.TCP,
        target="127.0.0.1",
        port=closed_port,
        timeout_seconds=2,
    )
    db.add(check)
    db.commit()

    _, evaluation = check_service.run_and_store(db, check)
    db.commit()
    assert evaluation.opened[0].alert_type == AlertType.TCP_DOWN


def test_run_all_active_skips_disabled_checks(db, server, http_server, closed_port):
    db.add(
        EndpointCheck(
            server_id=server.id,
            name="enabled",
            check_type=CheckType.HTTP,
            target=f"{http_server}/",
            timeout_seconds=2,
        )
    )
    db.add(
        EndpointCheck(
            server_id=server.id,
            name="disabled",
            check_type=CheckType.HTTP,
            target=f"http://127.0.0.1:{closed_port}/",
            is_active=False,
            timeout_seconds=2,
        )
    )
    db.commit()

    count, evaluation = check_service.run_all_active(db)
    db.commit()
    assert count == 1
    assert evaluation.opened == []


def test_update_and_delete_a_check(client, admin_headers, server, http_server):
    check_id = client.post(
        f"/api/v1/servers/{server.id}/checks",
        headers=admin_headers,
        json={"name": "temp", "check_type": "http", "target": f"{http_server}/"},
    ).json()["id"]

    updated = client.patch(
        f"/api/v1/checks/{check_id}", headers=admin_headers, json={"is_active": False}
    )
    assert updated.json()["is_active"] is False
    assert client.delete(f"/api/v1/checks/{check_id}", headers=admin_headers).status_code == 204
    assert client.get("/api/v1/checks", headers=admin_headers).json() == []


def test_running_an_unknown_check_returns_404(client, operator_headers):
    assert client.post("/api/v1/checks/999/run", headers=operator_headers).status_code == 404
