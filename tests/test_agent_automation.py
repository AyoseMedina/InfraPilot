"""Agent-side execution of the whitelisted automation tasks."""

from __future__ import annotations

import gzip
import time

import pytest

from agent.automation import registry, tasks
from agent.automation.tasks import TaskContext
from agent.config import AgentConfig
from agent.runner import CommandResult, run_command
from api.services.task_catalog import TASK_CATALOG


class RecordingRunner:
    """Captures the argv it is handed and returns a canned result."""

    def __init__(self, exit_code: int = 0, stdout: str = "done", stderr: str = "") -> None:
        self.result = CommandResult(exit_code, stdout, stderr)
        self.calls: list[list[str]] = []

    def __call__(self, args, timeout=None, cwd=None, env=None):
        self.calls.append(list(args))
        return self.result


@pytest.fixture
def linux_ctx():
    return TaskContext(config=AgentConfig(), system="Linux", runner=RecordingRunner())


@pytest.fixture
def windows_ctx():
    return TaskContext(config=AgentConfig(), system="Windows", runner=RecordingRunner())


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
def test_every_catalog_task_has_an_executor():
    assert registry.missing_executors() == []
    assert set(registry.EXECUTORS) == set(TASK_CATALOG)


def test_unknown_task_is_refused(linux_ctx):
    result, _ = registry.execute("run_shell", {"cmd": "rm -rf /"}, linux_ctx)
    assert not result.success
    assert "not supported" in result.error


def test_registry_revalidates_parameters(linux_ctx):
    """Even if the API were compromised, the agent re-checks the parameters."""
    result, _ = registry.execute("restart_service", {"service": "nginx; rm -rf /"}, linux_ctx)
    assert not result.success
    assert "invalid value" in result.error
    assert linux_ctx.runner.calls == []


def test_registry_reports_a_duration(linux_ctx):
    _, duration = registry.execute("docker_ps", {}, linux_ctx)
    assert duration >= 0


def test_registry_survives_a_crashing_executor(linux_ctx, monkeypatch):
    def boom(ctx, params):
        raise RuntimeError("kaboom")

    monkeypatch.setitem(registry.EXECUTORS, "docker_ps", boom)
    result, _ = registry.execute("docker_ps", {}, linux_ctx)
    assert not result.success
    assert "RuntimeError: kaboom" in result.error


# ---------------------------------------------------------------------------
# Service tasks
# ---------------------------------------------------------------------------
def test_restart_service_on_linux(linux_ctx):
    result, _ = registry.execute("restart_service", {"service": "nginx"}, linux_ctx)
    assert result.success
    assert linux_ctx.runner.calls == [["systemctl", "restart", "nginx"]]


def test_restart_service_on_windows_stops_then_starts(windows_ctx, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _: None)
    result, _ = registry.execute("restart_service", {"service": "MSSQLSERVER"}, windows_ctx)
    assert result.success
    assert windows_ctx.runner.calls == [
        ["sc.exe", "stop", "MSSQLSERVER"],
        ["sc.exe", "start", "MSSQLSERVER"],
    ]


def test_windows_restart_tolerates_an_already_stopped_service(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda _: None)

    class Runner(RecordingRunner):
        def __call__(self, args, timeout=None, cwd=None, env=None):
            self.calls.append(list(args))
            if args[1] == "stop":
                return CommandResult(1, "", "1062: The service has not been started")
            return CommandResult(0, "started")

    ctx = TaskContext(config=AgentConfig(), system="Windows", runner=Runner())
    result, _ = registry.execute("restart_service", {"service": "W32Time"}, ctx)
    assert result.success
    assert len(ctx.runner.calls) == 2


def test_failing_service_command_is_reported(linux_ctx):
    linux_ctx.runner.result = CommandResult(5, "", "Unit nginx.service not found")
    result, _ = registry.execute("restart_service", {"service": "nginx"}, linux_ctx)
    assert not result.success
    assert result.exit_code == 5
    assert "not found" in result.error


def test_start_and_stop_service(linux_ctx):
    registry.execute("start_service", {"service": "docker"}, linux_ctx)
    registry.execute("stop_service", {"service": "docker"}, linux_ctx)
    assert linux_ctx.runner.calls == [
        ["systemctl", "start", "docker"],
        ["systemctl", "stop", "docker"],
    ]


def test_service_status_task(linux_ctx):
    linux_ctx.runner.result = CommandResult(0, "active\n")
    result, _ = registry.execute("service_status", {"service": "nginx"}, linux_ctx)
    assert result.success
    assert "nginx: running" in result.output


def test_service_status_reports_unknown(linux_ctx):
    linux_ctx.runner.result = CommandResult(127, "", "not found")
    result, _ = registry.execute("service_status", {"service": "nginx"}, linux_ctx)
    assert not result.success


# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------
def test_restart_docker_container(linux_ctx):
    result, _ = registry.execute(
        "restart_docker_container", {"container": "infrapilot-api"}, linux_ctx
    )
    assert result.success
    assert linux_ctx.runner.calls == [["docker", "restart", "infrapilot-api"]]


def test_docker_ps(linux_ctx):
    linux_ctx.runner.result = CommandResult(0, "api\tUp 3 hours\tinfrapilot:latest")
    result, _ = registry.execute("docker_ps", {}, linux_ctx)
    assert result.success
    assert "Up 3 hours" in result.output
    assert linux_ctx.runner.calls[0][:2] == ["docker", "ps"]


def test_missing_docker_binary_is_reported(linux_ctx):
    linux_ctx.runner.result = CommandResult(127, "", "command not found: docker")
    result, _ = registry.execute("docker_ps", {}, linux_ctx)
    assert not result.success
    assert result.exit_code == 127


# ---------------------------------------------------------------------------
# Filesystem
# ---------------------------------------------------------------------------
def test_check_disk_space(linux_ctx):
    result, _ = registry.execute("check_disk_space", {}, linux_ctx)
    assert result.success
    assert "GB used" in result.output


def test_clear_temp_files(tmp_path, monkeypatch):
    import tempfile

    old = tmp_path / "old.tmp"
    new = tmp_path / "new.tmp"
    old.write_text("x" * 1024)
    new.write_text("y")
    ancient = time.time() - 30 * 86400
    import os

    os.utime(old, (ancient, ancient))
    (tmp_path / "subdir").mkdir()

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    ctx = TaskContext(config=AgentConfig(), system="Linux", runner=RecordingRunner())
    result, _ = registry.execute("clear_temp_files", {"older_than_days": 7}, ctx)

    assert result.success
    assert "Removed 1 file" in result.output
    assert not old.exists()
    assert new.exists()
    assert (tmp_path / "subdir").is_dir()


def test_rotate_logs(tmp_path):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    active = log_dir / "app.log"
    active.write_text("line one\nline two\n")
    (log_dir / "empty.log").write_text("")

    stale = log_dir / "app.20200101000000.log.gz"
    stale.write_bytes(b"old")
    import os

    ancient = time.time() - 400 * 86400
    os.utime(stale, (ancient, ancient))

    config = AgentConfig(log_directories={"app": str(log_dir)})
    ctx = TaskContext(config=config, system="Linux", runner=RecordingRunner())
    result, _ = registry.execute("rotate_logs", {"target": "app", "keep_days": 14}, ctx)

    assert result.success, result.error
    assert "Rotated 1 log file" in result.output
    assert "pruned 1 archive" in result.output
    assert active.read_text() == ""
    assert not stale.exists()

    archives = list(log_dir.glob("app.*.log.gz"))
    assert len(archives) == 1
    with gzip.open(archives[0], "rt") as handle:
        assert handle.read() == "line one\nline two\n"


def test_rotate_logs_rejects_undeclared_directories(linux_ctx):
    result, _ = registry.execute("rotate_logs", {"target": "secrets"}, linux_ctx)
    assert not result.success
    assert "not declared" in result.error


def test_rotate_logs_when_the_directory_is_missing(tmp_path):
    config = AgentConfig(log_directories={"app": str(tmp_path / "nope")})
    ctx = TaskContext(config=config, system="Linux", runner=RecordingRunner())
    result, _ = registry.execute("rotate_logs", {"target": "app"}, ctx)
    assert not result.success
    assert "does not exist" in result.error


# ---------------------------------------------------------------------------
# Databases
# ---------------------------------------------------------------------------
def test_database_connectivity_success(linux_ctx, monkeypatch):
    import socket
    import threading

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    threading.Thread(target=lambda: listener.accept(), daemon=True).start()

    linux_ctx.config.database_endpoints = {"main": f"127.0.0.1:{port}"}
    result, _ = registry.execute("test_database_connectivity", {"target": "main"}, linux_ctx)
    listener.close()

    assert result.success
    assert "reachable" in result.output


def test_database_connectivity_failure(linux_ctx):
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    linux_ctx.config.database_endpoints = {"main": f"127.0.0.1:{port}"}
    result, _ = registry.execute("test_database_connectivity", {"target": "main"}, linux_ctx)
    assert not result.success
    assert "unreachable" in result.error


def test_database_connectivity_requires_a_declared_endpoint(linux_ctx):
    result, _ = registry.execute("test_database_connectivity", {"target": "ghost"}, linux_ctx)
    assert not result.success
    assert "not declared" in result.error


def test_database_connectivity_rejects_a_malformed_endpoint(linux_ctx):
    linux_ctx.config.database_endpoints = {"main": "localhost"}
    result, _ = registry.execute("test_database_connectivity", {"target": "main"}, linux_ctx)
    assert not result.success
    assert "expected host:port" in result.error


def test_sqlite_backup_copies_the_file(tmp_path, linux_ctx):
    source_dir = tmp_path / "data"
    source_dir.mkdir()
    (source_dir / "app.db").write_bytes(b"sqlite-content")

    linux_ctx.config.databases = {"sqlite": {"path": str(source_dir)}}
    linux_ctx.config.backup_directory = str(tmp_path / "backups")

    result, _ = registry.execute(
        "database_backup", {"engine": "sqlite", "database": "app"}, linux_ctx
    )
    assert result.success, result.error

    backups = list((tmp_path / "backups").glob("app-*.db"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"sqlite-content"


def test_postgres_backup_builds_a_safe_argv(tmp_path, linux_ctx, monkeypatch):
    monkeypatch.setenv("PGPASS", "s3cret")
    linux_ctx.config.databases = {
        "postgresql": {"host": "db", "port": 5432, "user": "infra", "password_env": "PGPASS"}
    }
    linux_ctx.config.backup_directory = str(tmp_path / "backups")

    result, _ = registry.execute(
        "database_backup", {"engine": "postgresql", "database": "infrapilot"}, linux_ctx
    )
    assert result.success
    argv = linux_ctx.runner.calls[0]
    assert argv[0] == "pg_dump"
    assert argv[-1] == "infrapilot"
    assert "-U" in argv and "infra" in argv
    assert "s3cret" not in argv  # the password travels in the environment


def test_backup_requires_a_declared_engine(linux_ctx):
    result, _ = registry.execute(
        "database_backup", {"engine": "mysql", "database": "app"}, linux_ctx
    )
    assert not result.success
    assert "not declared" in result.error


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------
def test_check_updates_on_debian(linux_ctx):
    linux_ctx.runner.result = CommandResult(
        0, "Inst libc6 [2.36]\nInst openssl [3.0]\nConf libc6\n"
    )
    result, _ = registry.execute("check_system_updates", {}, linux_ctx)
    assert result.success
    assert "2 package(s)" in result.output


def test_check_updates_falls_back_to_dnf(linux_ctx):
    class Runner(RecordingRunner):
        def __call__(self, args, timeout=None, cwd=None, env=None):
            self.calls.append(list(args))
            if args[0] == "apt-get":
                return CommandResult(127, "", "command not found: apt-get")
            return CommandResult(100, "kernel.x86_64 6.1\nvim.x86_64 9.0\n")

    linux_ctx.runner = Runner()
    result, _ = registry.execute("check_system_updates", {}, linux_ctx)
    assert result.success
    assert "2 package(s)" in result.output
    assert [call[0] for call in linux_ctx.runner.calls] == ["apt-get", "dnf"]


def test_check_updates_without_a_package_manager(linux_ctx):
    linux_ctx.runner.result = CommandResult(127, "", "not found")
    result, _ = registry.execute("check_system_updates", {}, linux_ctx)
    assert not result.success
    assert "no supported package manager" in result.error


def test_check_updates_on_windows(windows_ctx):
    windows_ctx.runner.result = CommandResult(0, "Pending updates: 4")
    result, _ = registry.execute("check_system_updates", {}, windows_ctx)
    assert result.success
    assert "Pending updates: 4" in result.output
    assert windows_ctx.runner.calls[0][0] == "powershell.exe"


# ---------------------------------------------------------------------------
# The runner itself
# ---------------------------------------------------------------------------
def test_run_command_captures_output():
    result = run_command(["python", "-c", "print('hello')"])
    assert result.ok
    assert result.stdout.strip() == "hello"


def test_run_command_reports_a_non_zero_exit():
    result = run_command(["python", "-c", "import sys; sys.exit(3)"])
    assert not result.ok
    assert result.exit_code == 3


def test_run_command_handles_a_missing_binary():
    result = run_command(["definitely-not-a-real-binary-xyz"])
    assert result.exit_code == 127
    assert "not found" in result.stderr


def test_run_command_times_out():
    result = run_command(["python", "-c", "import time; time.sleep(5)"], timeout=1)
    assert result.timed_out
    assert result.exit_code == 124


def test_run_command_rejects_an_empty_argv():
    assert run_command([]).exit_code == 1


def test_run_command_does_not_use_a_shell():
    """A shell metacharacter must be treated as a literal argument."""
    result = run_command(["python", "-c", "import sys; print(sys.argv[1])", "a; rm -rf /"])
    assert result.stdout.strip() == "a; rm -rf /"


def test_task_result_helpers():
    ok = tasks.TaskResult.from_command(CommandResult(0, "out"), "custom")
    assert ok.success and ok.output == "custom"
    failed = tasks.TaskResult.from_command(CommandResult(1, "", "bad"))
    assert not failed.success and failed.error == "bad"
