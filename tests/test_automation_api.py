"""Automation task management, the job queue and the audit trail it produces."""

from __future__ import annotations

from datetime import timedelta

import pytest

from api.models import AutomationExecution, ExecutionStatus
from api.services import automation_service
from api.utils import utcnow


@pytest.fixture
def task(client, admin_headers, server):
    response = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={
            "name": "Restart nginx",
            "task_key": "restart_service",
            "server_id": server.id,
            "parameters": {"service": "nginx"},
            "description": "Restart the web server",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_catalog_is_exposed(client, viewer_headers):
    response = client.get("/api/v1/automation/catalog", headers=viewer_headers)
    assert response.status_code == 200
    keys = {item["key"] for item in response.json()}
    assert "restart_service" in keys
    assert "docker_ps" in keys

    restart = next(item for item in response.json() if item["key"] == "restart_service")
    assert restart["dangerous"] is True
    assert restart["parameters"][0]["name"] == "service"
    assert restart["parameters"][0]["required"] is True


def test_create_task(task, server):
    assert task["task_key"] == "restart_service"
    assert task["parameters"] == {"service": "nginx"}
    assert task["server_id"] == server.id
    assert task["created_by"] == "admin"


def test_create_task_with_unknown_key_is_rejected(client, admin_headers, server):
    response = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={"name": "evil", "task_key": "run_shell", "server_id": server.id},
    )
    assert response.status_code == 422
    assert "unknown automation task" in response.json()["detail"]


def test_create_task_with_injection_payload_is_rejected(client, admin_headers, server):
    response = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={
            "name": "evil",
            "task_key": "restart_service",
            "server_id": server.id,
            "parameters": {"service": "nginx; rm -rf /"},
        },
    )
    assert response.status_code == 422


def test_create_task_for_unknown_server(client, admin_headers):
    response = client.post(
        "/api/v1/automation/tasks",
        headers=admin_headers,
        json={"name": "x", "task_key": "docker_ps", "server_id": 4242},
    )
    assert response.status_code == 404


def test_execute_queues_a_pending_execution(client, operator_headers, task, db):
    response = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    assert body["requested_by"] == "operator"
    assert body["parameters"] == {"service": "nginx"}
    assert body["started_at"] is None


def test_execute_accepts_validated_overrides(client, operator_headers, task):
    response = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute",
        headers=operator_headers,
        json={"parameters": {"service": "apache2"}},
    )
    assert response.status_code == 202
    assert response.json()["parameters"] == {"service": "apache2"}


def test_execute_rejects_malicious_overrides(client, operator_headers, task):
    response = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute",
        headers=operator_headers,
        json={"parameters": {"service": "nginx && rm -rf /"}},
    )
    assert response.status_code == 422


def test_execute_a_disabled_task_is_rejected(client, admin_headers, operator_headers, task):
    client.patch(
        f"/api/v1/automation/tasks/{task['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    response = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )
    assert response.status_code == 422


def test_execution_is_audited(client, operator_headers, admin_headers, task):
    client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )
    logs = client.get(
        "/api/v1/audit", headers=admin_headers, params={"action": "execute_automation_task"}
    ).json()
    entry = logs["items"][0]
    assert entry["username"] == "operator"
    assert entry["target"] == "srv-web-01"
    assert entry["details"]["task_key"] == "restart_service"
    assert entry["result"] == "success"


# ---------------------------------------------------------------------------
# The agent side of the queue
# ---------------------------------------------------------------------------
def test_agent_claims_jobs_and_reports_results(
    client, operator_headers, agent_headers, task, db
):
    queued = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()

    jobs = client.get("/api/v1/agent/jobs", headers=agent_headers).json()
    assert len(jobs) == 1
    assert jobs[0]["execution_id"] == queued["id"]
    assert jobs[0]["task_key"] == "restart_service"
    assert jobs[0]["parameters"] == {"service": "nginx"}

    # Claiming marks the job as running, so a second poll returns nothing.
    assert client.get("/api/v1/agent/jobs", headers=agent_headers).json() == []

    result = client.post(
        f"/api/v1/agent/jobs/{queued['id']}/result",
        headers=agent_headers,
        json={
            "success": True,
            "output": "Service 'nginx' restarted",
            "exit_code": 0,
            "duration_ms": 1200,
        },
    )
    assert result.status_code == 200
    body = result.json()
    assert body["status"] == "success"
    assert body["output"] == "Service 'nginx' restarted"
    assert body["duration_ms"] == 1200
    assert body["finished_at"] is not None


def test_failed_job_is_recorded(client, operator_headers, agent_headers, task):
    queued = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()
    client.get("/api/v1/agent/jobs", headers=agent_headers)

    response = client.post(
        f"/api/v1/agent/jobs/{queued['id']}/result",
        headers=agent_headers,
        json={"success": False, "error": "unit nginx.service not found", "exit_code": 5},
    )
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == "unit nginx.service not found"


def test_job_result_is_audited(client, operator_headers, agent_headers, admin_headers, task):
    queued = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()
    client.get("/api/v1/agent/jobs", headers=agent_headers)
    client.post(
        f"/api/v1/agent/jobs/{queued['id']}/result",
        headers=agent_headers,
        json={"success": True, "output": "ok"},
    )

    logs = client.get(
        "/api/v1/audit", headers=admin_headers, params={"action": "restart_service"}
    ).json()
    assert logs["total"] == 1
    assert logs["items"][0]["username"] == "agent:srv-web-01"
    assert logs["items"][0]["result"] == "success"


def test_agents_cannot_report_on_another_servers_job(
    client, admin_headers, operator_headers, task, second_server, db
):
    queued = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()
    other_token = client.post(
        f"/api/v1/servers/{second_server.id}/tokens", headers=admin_headers, json={"name": "x"}
    ).json()["token"]

    response = client.post(
        f"/api/v1/agent/jobs/{queued['id']}/result",
        headers={"X-Agent-Token": other_token},
        json={"success": True},
    )
    assert response.status_code == 404


def test_result_cannot_be_submitted_twice(client, operator_headers, agent_headers, task):
    queued = client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    ).json()
    client.get("/api/v1/agent/jobs", headers=agent_headers)
    payload = {"success": True, "output": "ok"}
    assert (
        client.post(
            f"/api/v1/agent/jobs/{queued['id']}/result", headers=agent_headers, json=payload
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/agent/jobs/{queued['id']}/result", headers=agent_headers, json=payload
        ).status_code
        == 409
    )


def test_report_advertises_pending_jobs(client, operator_headers, agent_headers, task, server):
    client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )
    response = client.post(
        "/api/v1/agent/report",
        headers=agent_headers,
        json={
            "hostname": server.hostname,
            "cpu_percent": 5,
            "memory_percent": 5,
            "disk_percent": 5,
        },
    )
    assert response.json()["pending_jobs"] == 1


def test_execution_history_filters(client, operator_headers, viewer_headers, task):
    for _ in range(3):
        client.post(
            f"/api/v1/automation/tasks/{task['id']}/execute",
            headers=operator_headers,
            json={},
        )

    history = client.get("/api/v1/automation/executions", headers=viewer_headers).json()
    assert history["total"] == 3

    pending = client.get(
        "/api/v1/automation/executions",
        headers=viewer_headers,
        params={"execution_status": "pending"},
    ).json()
    assert pending["total"] == 3

    done = client.get(
        "/api/v1/automation/executions",
        headers=viewer_headers,
        params={"execution_status": "success"},
    ).json()
    assert done["total"] == 0


def test_stale_executions_are_cancelled(db, server, admin_user):
    from api.services.automation_service import create_task

    task_row = create_task(
        db,
        name="Disk check",
        task_key="check_disk_space",
        server=server,
        parameters={},
        description=None,
        created_by="admin",
    )
    execution = automation_service.enqueue_execution(db, task_row, requested_by="admin")
    execution.created_at = utcnow() - timedelta(hours=2)
    db.commit()

    assert automation_service.expire_stale_executions(db) == 1
    db.commit()
    db.refresh(execution)
    assert execution.status == ExecutionStatus.CANCELLED
    assert "timed out" in execution.error


def test_recent_executions_are_not_cancelled(db, server):
    from api.services.automation_service import create_task

    task_row = create_task(
        db,
        name="Disk check",
        task_key="check_disk_space",
        server=server,
        parameters={},
        description=None,
        created_by="admin",
    )
    automation_service.enqueue_execution(db, task_row, requested_by="admin")
    assert automation_service.expire_stale_executions(db) == 0


def test_deleting_a_task_removes_its_executions(client, admin_headers, operator_headers, task, db):
    client.post(
        f"/api/v1/automation/tasks/{task['id']}/execute", headers=operator_headers, json={}
    )
    assert client.delete(
        f"/api/v1/automation/tasks/{task['id']}", headers=admin_headers
    ).status_code == 204

    db.expire_all()
    assert db.query(AutomationExecution).count() == 0
