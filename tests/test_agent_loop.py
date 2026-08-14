"""The agent's API client and its collect → report → run-jobs loop.

These tests drive the real agent code against the real API through an
``httpx``-backed opener, so the two halves of InfraPilot are exercised end to
end without a network listener.
"""

from __future__ import annotations

import io
import json
import urllib.error
from urllib.request import Request

import pytest

from agent import agent as agent_module
from agent.automation.tasks import TaskContext
from agent.config import AgentConfig, load_config
from agent.runner import CommandResult
from agent.services.api_client import ApiError, InfraPilotClient


class _FakeResponse(io.BytesIO):
    """Minimal stand-in for the object ``urlopen`` returns."""

    def __init__(self, status: int, body: bytes) -> None:
        super().__init__(body)
        self.status = status
        self.length = len(body)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


def make_opener(client):
    """Route the agent's urllib calls into the FastAPI TestClient."""

    def opener(request: Request, timeout=None, context=None):
        method = request.get_method()
        url = request.full_url.replace("http://agent-test", "")
        headers = dict(request.headers)
        body = request.data.decode("utf-8") if request.data else None

        response = client.request(
            method,
            url,
            headers={key.title(): value for key, value in headers.items()},
            content=body,
        )
        if response.status_code >= 400:
            raise urllib.error.HTTPError(
                url, response.status_code, response.reason_phrase, {}, io.BytesIO(response.content)
            )
        return _FakeResponse(response.status_code, response.content)

    return opener


@pytest.fixture
def api_client(client, agent_token):
    return InfraPilotClient(
        "http://agent-test", agent_token, opener=make_opener(client)
    )


@pytest.fixture
def agent_config(server):
    return AgentConfig(
        api_url="http://agent-test",
        token="unused",
        hostname=server.hostname,
        services=["nginx"],
        interval_seconds=1,
    )


class FakeRunner:
    def __init__(self, result: CommandResult | None = None) -> None:
        self.result = result or CommandResult(0, "active\n")
        self.calls: list[list[str]] = []

    def __call__(self, args, timeout=None, cwd=None, env=None):
        self.calls.append(list(args))
        return self.result


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
def test_client_sends_the_agent_token(api_client, server):
    response = api_client.send_report(
        {
            "hostname": server.hostname,
            "cpu_percent": 1,
            "memory_percent": 2,
            "disk_percent": 3,
        }
    )
    assert response["server_id"] == server.id


def test_client_raises_on_a_rejected_report(client, api_client, server):
    with pytest.raises(ApiError) as exc:
        api_client.send_report(
            {
                "hostname": "someone-else",
                "cpu_percent": 1,
                "memory_percent": 2,
                "disk_percent": 3,
            }
        )
    assert exc.value.status_code == 403
    assert "hostname" in str(exc.value)


def test_client_raises_on_a_bad_token(client, server):
    bad = InfraPilotClient("http://agent-test", "wrong", opener=make_opener(client))
    with pytest.raises(ApiError) as exc:
        bad.fetch_jobs()
    assert exc.value.status_code == 401


def test_client_reports_an_unreachable_api():
    offline = InfraPilotClient("http://127.0.0.1:1", "token", timeout=1)
    with pytest.raises(ApiError):
        offline.fetch_jobs()


def test_client_urls_are_built_from_the_base_url():
    config = AgentConfig(api_url="https://infra.example.com/")
    assert config.report_url == "https://infra.example.com/api/v1/agent/report"
    assert config.jobs_url == "https://infra.example.com/api/v1/agent/jobs"
    assert config.job_result_url(7).endswith("/api/v1/agent/jobs/7/result")


# ---------------------------------------------------------------------------
# Report building
# ---------------------------------------------------------------------------
def test_build_report_matches_the_api_schema(agent_config, monkeypatch):
    from api.schemas.metric import AgentReport

    monkeypatch.setattr(
        agent_module.service_collector,
        "detect_services",
        lambda names, system=None: [
            agent_module.service_collector.ServiceObservation(name, "running", "active")
            for name in names
        ],
    )
    report = agent_module.build_report(agent_config, cpu_interval=0.05)
    parsed = AgentReport(**report)
    assert parsed.hostname == agent_config.hostname
    assert parsed.services[0].name == "nginx"
    assert parsed.services[0].is_critical is True


def test_build_report_marks_only_configured_services_as_critical(agent_config, monkeypatch):
    agent_config.services = ["nginx", "cups"]
    agent_config.critical_services = ["nginx"]
    monkeypatch.setattr(
        agent_module.service_collector,
        "detect_services",
        lambda names, system=None: [
            agent_module.service_collector.ServiceObservation(name, "running", "active")
            for name in names
        ],
    )
    report = agent_module.build_report(agent_config, cpu_interval=0.05)
    critical = {item["name"]: item["is_critical"] for item in report["services"]}
    assert critical == {"nginx": True, "cups": False}


# ---------------------------------------------------------------------------
# Full cycle
# ---------------------------------------------------------------------------
def test_cycle_reports_metrics_and_runs_a_queued_job(
    client, api_client, agent_config, admin_headers, operator_headers, server, monkeypatch
):
    monkeypatch.setattr(
        agent_module.service_collector,
        "detect_services",
        lambda names, system=None: [
            agent_module.service_collector.ServiceObservation(name, "running", "active")
            for name in names
        ],
    )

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
    execution = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()

    runner = FakeRunner(CommandResult(0, "nginx restarted"))
    ctx = TaskContext(config=agent_config, system="Linux", runner=runner)

    outcome = agent_module.run_cycle(agent_config, api_client, ctx)

    assert outcome["report"]["server_id"] == server.id
    assert outcome["report"]["pending_jobs"] == 1
    assert len(outcome["jobs"]) == 1
    assert outcome["jobs"][0]["success"] is True
    assert runner.calls == [["systemctl", "restart", "nginx"]]

    stored = client.get(
        f"/api/v1/automation/executions/{execution['id']}", headers=operator_headers
    ).json()
    assert stored["status"] == "success"
    assert stored["duration_ms"] is not None


def test_cycle_reports_a_failed_job(
    client, api_client, agent_config, admin_headers, operator_headers, server, monkeypatch
):
    monkeypatch.setattr(
        agent_module.service_collector, "detect_services", lambda names, system=None: []
    )
    task = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={
            "name": "Restart missing",
            "task_key": "restart_service",
            "server_id": server.id,
            "parameters": {"service": "ghost"},
        },
    ).json()
    execution = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()

    ctx = TaskContext(
        config=agent_config,
        system="Linux",
        runner=FakeRunner(CommandResult(5, "", "Unit ghost.service not found")),
    )
    agent_module.run_cycle(agent_config, api_client, ctx)

    stored = client.get(
        f"/api/v1/automation/executions/{execution['id']}", headers=operator_headers
    ).json()
    assert stored["status"] == "failed"
    assert "not found" in stored["error"]


def test_cycle_skips_the_job_poll_when_nothing_is_queued(
    api_client, agent_config, server, monkeypatch
):
    monkeypatch.setattr(
        agent_module.service_collector, "detect_services", lambda names, system=None: []
    )
    called = False

    def spy(*args, **kwargs):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(agent_module, "run_pending_jobs", spy)
    ctx = TaskContext(config=agent_config, system="Linux", runner=FakeRunner())
    agent_module.run_cycle(agent_config, api_client, ctx)
    assert called is False


def test_run_pending_jobs_survives_an_api_error(agent_config):
    class BrokenClient:
        def fetch_jobs(self, limit=5):
            raise ApiError("boom")

    ctx = TaskContext(config=agent_config, system="Linux", runner=FakeRunner())
    assert agent_module.run_pending_jobs(BrokenClient(), ctx) == []


def test_runner_keeps_going_after_a_failed_cycle(agent_config, monkeypatch):
    calls = {"count": 0}

    def failing_cycle(*args, **kwargs):
        calls["count"] += 1
        raise ApiError("network down")

    monkeypatch.setattr(agent_module, "run_cycle", failing_cycle)
    monkeypatch.setattr(agent_module.time, "sleep", lambda _: None)

    runner = agent_module.AgentRunner(agent_config, client=object())
    assert runner.run_forever(max_cycles=3) == 3
    assert calls["count"] == 3


def test_stop_interrupts_the_loop(agent_config, monkeypatch):
    runner = agent_module.AgentRunner(agent_config, client=object())

    def stop_after_first(*args, **kwargs):
        runner.stop()
        return {}

    monkeypatch.setattr(agent_module, "run_cycle", stop_after_first)
    assert runner.run_forever() == 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def test_selftest_command_succeeds(capsys):
    assert agent_module.main(["selftest"]) == 0
    output = capsys.readouterr().out
    assert "selftest OK" in output
    assert "executors:" in output


def test_collect_command_emits_valid_json(capsys):
    assert agent_module.main(["collect"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "cpu_percent" in payload
    assert "services" in payload


def test_run_without_a_token_fails_cleanly(monkeypatch, capsys):
    monkeypatch.delenv("INFRAPILOT_AGENT_TOKEN", raising=False)
    assert agent_module.main(["run"]) == 2
    assert "No agent token" in capsys.readouterr().err


def test_config_file_is_loaded(tmp_path):
    config_file = tmp_path / "agent.json"
    config_file.write_text(
        json.dumps(
            {
                "api_url": "http://api.internal:8000",
                "services": ["nginx", "docker"],
                "log_directories": {"app": "/var/log/app"},
            }
        ),
        encoding="utf-8",
    )
    config = load_config(config_file)
    assert config.api_url == "http://api.internal:8000"
    assert config.services == ["nginx", "docker"]
    assert config.log_directories == {"app": "/var/log/app"}


def test_missing_config_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "nope.json")


def test_environment_overrides_the_config_file(tmp_path, monkeypatch):
    config_file = tmp_path / "agent.json"
    config_file.write_text(json.dumps({"api_url": "http://from-file"}), encoding="utf-8")
    monkeypatch.setenv("INFRAPILOT_API_URL", "http://from-env")
    assert load_config(config_file).api_url == "http://from-env"


def test_default_services_depend_on_the_platform():
    config = AgentConfig()
    assert "nginx" in config.default_services("Linux")
    assert "MSSQLSERVER" in config.default_services("Windows")
    config.services = ["custom"]
    assert config.default_services("Linux") == ["custom"]
