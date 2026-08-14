"""Service state detection for Windows and Linux."""

from __future__ import annotations

import platform
import re
from dataclasses import dataclass

from agent.runner import Runner, run_command
from api.services.task_catalog import SAFE_NAME

#: ``sc.exe`` translates its field labels (``STATE`` / ``ESTADO`` / ``ÉTAT``…)
#: but not the state token itself, so every ``<code> <NAME>`` pair is scanned
#: and the one carrying a known state name wins. This also skips the
#: ``TYPE : 10 WIN32_OWN_PROCESS`` line, which has the same shape.
WINDOWS_FIELD_RE = re.compile(r":\s*(\d+)\s+([A-Z_]+)")

#: Mapping used when the platform reports a raw state string.
LINUX_RUNNING_STATES = {"active", "activating", "reloading"}
LINUX_STOPPED_STATES = {"inactive", "failed", "deactivating"}
WINDOWS_RUNNING_STATES = {"RUNNING", "START_PENDING", "CONTINUE_PENDING"}
WINDOWS_STOPPED_STATES = {"STOPPED", "STOP_PENDING", "PAUSE_PENDING", "PAUSED"}


@dataclass(frozen=True)
class ServiceObservation:
    name: str
    state: str  # running | stopped | unknown
    detail: str | None = None


def is_valid_service_name(name: str) -> bool:
    """Only conservative identifiers may reach a subprocess call."""
    return bool(re.match(SAFE_NAME, name or ""))


def _linux_state(name: str, runner: Runner) -> ServiceObservation:
    result = runner(["systemctl", "is-active", name], timeout=15)
    raw = result.text.splitlines()[0].strip().lower() if result.text else ""

    if raw in LINUX_RUNNING_STATES:
        return ServiceObservation(name, "running", raw)
    if raw in LINUX_STOPPED_STATES:
        return ServiceObservation(name, "stopped", raw)
    if result.exit_code == 127:
        return ServiceObservation(name, "unknown", "systemctl not available")
    if raw == "unknown" or not raw:
        return ServiceObservation(name, "unknown", raw or "no output")
    return ServiceObservation(name, "unknown", raw)


def _windows_state(name: str, runner: Runner) -> ServiceObservation:
    result = runner(["sc.exe", "query", name], timeout=15)
    output = f"{result.stdout}\n{result.stderr}"

    for _code, token in WINDOWS_FIELD_RE.findall(output):
        if token in WINDOWS_RUNNING_STATES:
            return ServiceObservation(name, "running", token.lower())
        if token in WINDOWS_STOPPED_STATES:
            return ServiceObservation(name, "stopped", token.lower())

    if "1060" in output or "does not exist" in output.lower():
        return ServiceObservation(name, "unknown", "service not installed")
    if result.exit_code == 127:
        return ServiceObservation(name, "unknown", "sc.exe not available")
    return ServiceObservation(name, "unknown", result.text[:120] or "no output")


def detect_service(
    name: str, system: str | None = None, runner: Runner | None = None
) -> ServiceObservation:
    """Report the state of one service on this machine."""
    if not is_valid_service_name(name):
        return ServiceObservation(name, "unknown", "invalid service name")

    system = system or platform.system()
    runner = runner or run_command
    if system == "Windows":
        return _windows_state(name, runner)
    return _linux_state(name, runner)


def detect_services(
    names: list[str], system: str | None = None, runner: Runner | None = None
) -> list[ServiceObservation]:
    """Report the state of several services."""
    return [detect_service(name, system=system, runner=runner) for name in names]
