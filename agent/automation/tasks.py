"""Implementations of the whitelisted automation tasks.

Each executor receives already-validated parameters (the catalog validated them
on the API side and the registry validates them again locally) plus the agent
configuration. Nothing here builds a shell string.
"""

from __future__ import annotations

import gzip
import json
import os
import platform
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from agent.collectors import system as system_collector
from agent.collectors.services import detect_service, is_valid_service_name
from agent.config import AgentConfig
from agent.runner import CommandResult, Runner, run_command
from api.services.checks import tcp_check

WINDOWS_UPDATE_PS = (
    "$session = New-Object -ComObject Microsoft.Update.Session; "
    "$result = $session.CreateUpdateSearcher().Search('IsInstalled=0'); "
    "Write-Output ('Pending updates: ' + $result.Updates.Count)"
)


@dataclass
class TaskResult:
    """Outcome of one automation task."""

    success: bool
    output: str = ""
    error: str | None = None
    exit_code: int | None = None

    @classmethod
    def from_command(cls, result: CommandResult, success_message: str = "") -> TaskResult:
        if result.ok:
            return cls(True, (success_message or result.text)[:20000], None, result.exit_code)
        return cls(False, result.stdout[:20000], (result.stderr or result.stdout)[:5000] or "command failed", result.exit_code)


@dataclass
class TaskContext:
    """Everything an executor is allowed to touch."""

    config: AgentConfig
    system: str = ""
    runner: Runner = run_command

    def __post_init__(self) -> None:
        if not self.system:
            self.system = platform.system()

    @property
    def is_windows(self) -> bool:
        return self.system == "Windows"


# ---------------------------------------------------------------------------
# Service management
# ---------------------------------------------------------------------------
def _service_command(ctx: TaskContext, action: str, service: str) -> list[str]:
    if ctx.is_windows:
        return ["sc.exe", action, service]
    return ["systemctl", action, service]


def _manage_service(ctx: TaskContext, action: str, params: dict[str, Any]) -> TaskResult:
    service = params["service"]
    if not is_valid_service_name(service):
        return TaskResult(False, error=f"invalid service name: {service!r}")

    if ctx.is_windows and action == "restart":
        stop = ctx.runner(_service_command(ctx, "stop", service), timeout=60)
        # 1062 means "service not started", which is fine before a start.
        if not stop.ok and "1062" not in f"{stop.stdout}{stop.stderr}":
            return TaskResult.from_command(stop)
        time.sleep(1)
        start = ctx.runner(_service_command(ctx, "start", service), timeout=60)
        return TaskResult.from_command(start, f"Service '{service}' restarted")

    result = ctx.runner(_service_command(ctx, action, service), timeout=60)
    return TaskResult.from_command(result, f"Service '{service}' {action}ed")


def restart_service(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    return _manage_service(ctx, "restart", params)


def start_service(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    return _manage_service(ctx, "start", params)


def stop_service(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    return _manage_service(ctx, "stop", params)


def service_status(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    observation = detect_service(params["service"], system=ctx.system, runner=ctx.runner)
    return TaskResult(
        success=observation.state != "unknown",
        output=f"{observation.name}: {observation.state} ({observation.detail or '-'})",
        error=None if observation.state != "unknown" else "service state could not be determined",
    )


# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------
def restart_docker_container(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    container = params["container"]
    result = ctx.runner(["docker", "restart", container], timeout=120)
    return TaskResult.from_command(result, f"Container '{container}' restarted")


def docker_ps(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    result = ctx.runner(
        ["docker", "ps", "--format", "{{.Names}}\t{{.Status}}\t{{.Image}}"], timeout=60
    )
    return TaskResult.from_command(result)


# ---------------------------------------------------------------------------
# Filesystem maintenance
# ---------------------------------------------------------------------------
def check_disk_space(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    report = system_collector.disk_usage_report()
    lines = [
        f"{item['mountpoint']}: {item['used_gb']}/{item['total_gb']} GB used "
        f"({item['percent']}%), {item['free_gb']} GB free"
        for item in report
    ]
    return TaskResult(True, "\n".join(lines) or "no partitions found")


def clear_temp_files(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    """Delete files older than ``older_than_days`` from the temp directory."""
    import tempfile

    days = int(params.get("older_than_days", 7))
    temp_dir = Path(tempfile.gettempdir())
    if not temp_dir.is_dir():
        return TaskResult(False, error=f"temp directory not found: {temp_dir}")

    cutoff = time.time() - days * 86400
    removed = 0
    freed = 0
    skipped = 0
    for entry in temp_dir.iterdir():
        if not entry.is_file():
            continue
        try:
            stat = entry.stat()
            if stat.st_mtime >= cutoff:
                continue
            size = stat.st_size
            entry.unlink()
            removed += 1
            freed += size
        except OSError:
            skipped += 1

    return TaskResult(
        True,
        f"Removed {removed} file(s) older than {days} day(s) from {temp_dir}, "
        f"freed {round(freed / (1024 ** 2), 2)} MB, skipped {skipped} locked file(s)",
    )


def rotate_logs(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    """Compress ``*.log`` files in a configured directory and prune old archives."""
    key = params["target"]
    keep_days = int(params.get("keep_days", 14))
    configured = ctx.config.log_directories.get(key)
    if not configured:
        return TaskResult(
            False,
            error=f"log directory '{key}' is not declared in the agent configuration",
        )

    directory = Path(configured)
    if not directory.is_dir():
        return TaskResult(False, error=f"log directory does not exist: {directory}")

    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    rotated: list[str] = []
    for log_file in sorted(directory.glob("*.log")):
        if log_file.stat().st_size == 0:
            continue
        archive = log_file.with_name(f"{log_file.stem}.{stamp}.log.gz")
        with log_file.open("rb") as source, gzip.open(archive, "wb") as target:
            shutil.copyfileobj(source, target)
        log_file.write_bytes(b"")
        rotated.append(archive.name)

    cutoff = time.time() - keep_days * 86400
    pruned = 0
    for archive in directory.glob("*.log.gz"):
        if archive.stat().st_mtime < cutoff:
            archive.unlink()
            pruned += 1

    return TaskResult(
        True,
        f"Rotated {len(rotated)} log file(s) in {directory} and pruned {pruned} "
        f"archive(s) older than {keep_days} day(s)",
    )


# ---------------------------------------------------------------------------
# Databases
# ---------------------------------------------------------------------------
def test_database_connectivity(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    key = params["target"]
    endpoint = ctx.config.database_endpoints.get(key)
    if not endpoint:
        return TaskResult(
            False,
            error=f"database endpoint '{key}' is not declared in the agent configuration",
        )

    host, _, raw_port = endpoint.rpartition(":")
    if not host or not raw_port.isdigit():
        return TaskResult(False, error=f"invalid endpoint '{endpoint}', expected host:port")

    outcome = tcp_check(host, int(raw_port), timeout=5.0)
    if outcome.is_up:
        return TaskResult(True, f"{endpoint} reachable in {outcome.latency_ms} ms")
    return TaskResult(False, error=f"{endpoint} unreachable: {outcome.error}")


def database_backup(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    """Dump a database into the configured backup directory."""
    engine = params["engine"]
    database = params["database"]
    settings = ctx.config.databases.get(engine)
    if settings is None:
        return TaskResult(
            False,
            error=f"engine '{engine}' is not declared in the agent configuration",
        )

    backup_dir = Path(ctx.config.backup_directory)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")

    host = str(settings.get("host", "localhost"))
    port = str(settings.get("port", ""))
    user = str(settings.get("user", ""))
    password_env = str(settings.get("password_env", ""))
    env = dict(os.environ)

    if engine == "sqlite":
        source = Path(str(settings.get("path", ""))) / f"{database}.db"
        if not source.is_file():
            source = Path(str(settings.get("path", "")))
        if not source.is_file():
            return TaskResult(False, error=f"sqlite database file not found: {source}")
        destination = backup_dir / f"{database}-{stamp}.db"
        shutil.copy2(source, destination)
        return TaskResult(True, f"Backup written to {destination}")

    if engine == "postgresql":
        destination = backup_dir / f"{database}-{stamp}.dump"
        if password_env and os.getenv(password_env):
            env["PGPASSWORD"] = os.environ[password_env]
        args = ["pg_dump", "-h", host, "-F", "c", "-f", str(destination)]
        if port:
            args += ["-p", port]
        if user:
            args += ["-U", user]
        args.append(database)
    elif engine == "mysql":
        destination = backup_dir / f"{database}-{stamp}.sql"
        args = ["mysqldump", "-h", host, f"--result-file={destination}"]
        if port:
            args += ["-P", port]
        if user:
            args += ["-u", user]
        if password_env and os.getenv(password_env):
            args.append(f"--password={os.environ[password_env]}")
        args.append(database)
    elif engine == "sqlserver":
        destination = backup_dir / f"{database}-{stamp}.bak"
        args = [
            "sqlcmd",
            "-S",
            host,
            "-Q",
            f"BACKUP DATABASE [{database}] TO DISK='{destination}'",
        ]
        if user:
            args += ["-U", user]
        if password_env and os.getenv(password_env):
            args += ["-P", os.environ[password_env]]
    else:  # pragma: no cover - the catalog restricts the choices
        return TaskResult(False, error=f"unsupported engine: {engine}")

    result = ctx.runner(args, timeout=1800, env=env)
    return TaskResult.from_command(result, f"Backup written to {destination}")


# ---------------------------------------------------------------------------
# Updates
# ---------------------------------------------------------------------------
def check_system_updates(ctx: TaskContext, params: dict[str, Any]) -> TaskResult:
    if ctx.is_windows:
        result = ctx.runner(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_UPDATE_PS],
            timeout=300,
        )
        return TaskResult.from_command(result)

    apt = ctx.runner(["apt-get", "-s", "-q", "upgrade"], timeout=300)
    if apt.exit_code != 127:
        upgradable = [
            line for line in apt.stdout.splitlines() if line.startswith("Inst ")
        ]
        if apt.ok:
            return TaskResult(True, f"{len(upgradable)} package(s) can be upgraded")
        return TaskResult.from_command(apt)

    dnf = ctx.runner(["dnf", "-q", "check-update"], timeout=300)
    if dnf.exit_code == 127:
        return TaskResult(False, error="no supported package manager found (apt-get, dnf)")
    # dnf exits 100 when updates are available, 0 when there are none.
    if dnf.exit_code in (0, 100):
        lines = [line for line in dnf.stdout.splitlines() if line.strip()]
        return TaskResult(True, f"{len(lines)} package(s) can be upgraded")
    return TaskResult.from_command(dnf)


def describe_json(payload: Any) -> str:
    """Render structured task output deterministically."""
    return json.dumps(payload, indent=2, sort_keys=True, default=str)


def older_than(days: int) -> datetime:
    """Helper used by the maintenance tasks (kept public for tests)."""
    return datetime.now(UTC) - timedelta(days=days)
