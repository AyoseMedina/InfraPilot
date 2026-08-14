"""Agent collectors: system snapshot and service detection."""

from __future__ import annotations

import pytest

from agent.collectors import endpoints, services, system
from agent.runner import CommandResult


def fake_runner(exit_code=0, stdout="", stderr=""):
    def _run(args, timeout=None, cwd=None, env=None):
        _run.calls.append(list(args))
        return CommandResult(exit_code, stdout, stderr)

    _run.calls = []
    return _run


# ---------------------------------------------------------------------------
# System snapshot
# ---------------------------------------------------------------------------
def test_collect_returns_a_normalised_snapshot():
    snapshot = system.collect(cpu_interval=0.05)
    assert snapshot.hostname
    assert snapshot.os
    assert 0 <= snapshot.cpu_percent <= 100
    assert 0 <= snapshot.memory_percent <= 100
    assert 0 <= snapshot.disk_percent <= 100
    assert snapshot.memory_total_mb > 0
    assert snapshot.disk_total_gb > 0
    assert snapshot.uptime_seconds > 0


def test_snapshot_is_serialisable():
    payload = system.collect(cpu_interval=0.05).as_dict()
    assert set(payload) >= {"hostname", "os", "cpu_percent", "uptime_seconds"}


def test_collect_falls_back_when_the_disk_path_is_invalid():
    snapshot = system.collect(disk_path="/definitely/not/a/mount", cpu_interval=0.05)
    assert snapshot.disk_percent >= 0


def test_describe_os_is_not_empty():
    assert system.describe_os().strip()


def test_disk_usage_report_has_expected_keys():
    report = system.disk_usage_report()
    assert report
    assert set(report[0]) == {
        "mountpoint",
        "filesystem",
        "total_gb",
        "used_gb",
        "free_gb",
        "percent",
    }


def test_default_disk_path_matches_the_platform():
    assert system.default_disk_path() in ("/", "C:\\")


# ---------------------------------------------------------------------------
# Service detection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        ("active\n", "running"),
        ("activating\n", "running"),
        ("inactive\n", "stopped"),
        ("failed\n", "stopped"),
        ("unknown\n", "unknown"),
        ("", "unknown"),
    ],
)
def test_linux_service_states(stdout, expected):
    runner = fake_runner(0 if "active" in stdout else 3, stdout)
    observation = services.detect_service("nginx", system="Linux", runner=runner)
    assert observation.state == expected
    assert runner.calls == [["systemctl", "is-active", "nginx"]]


WINDOWS_EN = """SERVICE_NAME: MSSQLSERVER
        TYPE               : 10  WIN32_OWN_PROCESS
        STATE              : {code}  {state}
        WIN32_EXIT_CODE    : 0  (0x0)
"""

#: Real output from a Spanish Windows 11 host: sc.exe translates the labels
#: but not the state token.
WINDOWS_ES = """NOMBRE_SERVICIO: MSSQLSERVER
        TIPO               : 10  WIN32_OWN_PROCESS
        ESTADO             : {code}  {state}
        CODIGO_SALIDA_WIN32: 0  (0x0)
"""

WINDOWS_FR = """SERVICE_NAME: MSSQLSERVER
        TYPE               : 30  WIN32
        ÉTAT               : {code}  {state}
"""


@pytest.mark.parametrize("template", [WINDOWS_EN, WINDOWS_ES, WINDOWS_FR], ids=["en", "es", "fr"])
@pytest.mark.parametrize(
    ("code", "state", "expected"),
    [
        (4, "RUNNING", "running"),
        (2, "START_PENDING", "running"),
        (1, "STOPPED", "stopped"),
        (3, "STOP_PENDING", "stopped"),
        (7, "PAUSED", "stopped"),
    ],
)
def test_windows_service_states(template, code, state, expected):
    """The label is localised; the state token and the type line must not confuse us."""
    runner = fake_runner(0, template.format(code=code, state=state))
    observation = services.detect_service("MSSQLSERVER", system="Windows", runner=runner)
    assert observation.state == expected
    assert observation.detail == state.lower()
    assert runner.calls == [["sc.exe", "query", "MSSQLSERVER"]]


def test_windows_type_line_is_not_mistaken_for_a_state():
    runner = fake_runner(0, "        TIPO               : 10  WIN32_OWN_PROCESS\n")
    observation = services.detect_service("svc", system="Windows", runner=runner)
    assert observation.state == "unknown"


def test_windows_missing_service():
    runner = fake_runner(1060, "", "The specified service does not exist")
    observation = services.detect_service("ghost", system="Windows", runner=runner)
    assert observation.state == "unknown"
    assert observation.detail == "service not installed"


def test_missing_systemctl_is_reported():
    runner = fake_runner(127, "", "command not found: systemctl")
    observation = services.detect_service("nginx", system="Linux", runner=runner)
    assert observation.state == "unknown"
    assert "systemctl" in observation.detail


@pytest.mark.parametrize(
    "name", ["nginx; rm -rf /", "$(id)", "../../etc/passwd", "", "a b"]
)
def test_invalid_service_names_never_reach_a_subprocess(name):
    runner = fake_runner(0, "active")
    observation = services.detect_service(name, system="Linux", runner=runner)
    assert observation.state == "unknown"
    assert observation.detail == "invalid service name"
    assert runner.calls == []


def test_detect_services_batches():
    runner = fake_runner(0, "active")
    observations = services.detect_services(["nginx", "docker"], system="Linux", runner=runner)
    assert [item.name for item in observations] == ["nginx", "docker"]
    assert all(item.state == "running" for item in observations)


# ---------------------------------------------------------------------------
# Endpoint probes
# ---------------------------------------------------------------------------
def test_probe_dispatches_on_the_target_shape():
    assert not endpoints.probe("127.0.0.1").is_up  # no port
    assert "port" in endpoints.probe("127.0.0.1").error
    assert not endpoints.probe("127.0.0.1:notaport").is_up
