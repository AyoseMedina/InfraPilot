"""The automation whitelist is what keeps InfraPilot from being a remote shell."""

from __future__ import annotations

import pytest

from api.services.task_catalog import (
    TASK_CATALOG,
    TaskValidationError,
    get_task_definition,
    list_task_definitions,
    validate_task,
)

INJECTION_ATTEMPTS = [
    "nginx; rm -rf /",
    "nginx && shutdown -h now",
    "nginx | cat /etc/shadow",
    "$(whoami)",
    "`id`",
    "../../etc/passwd",
    "nginx\nrm -rf /",
    "nginx & del C:\\Windows",
    "> /etc/passwd",
    "'; DROP TABLE servers; --",
]


def test_every_catalog_key_matches_its_definition():
    for key, definition in TASK_CATALOG.items():
        assert key == definition.key


def test_unknown_task_is_rejected():
    with pytest.raises(TaskValidationError, match="unknown automation task"):
        validate_task("rm_rf_slash", {})


def test_arbitrary_commands_cannot_be_smuggled_as_parameters():
    with pytest.raises(TaskValidationError, match="unknown parameter"):
        validate_task("docker_ps", {"command": "rm -rf /"})


@pytest.mark.parametrize("payload", INJECTION_ATTEMPTS)
def test_shell_metacharacters_are_rejected(payload):
    with pytest.raises(TaskValidationError, match="invalid value"):
        validate_task("restart_service", {"service": payload})


def test_valid_service_names_are_accepted():
    assert validate_task("restart_service", {"service": "nginx"}) == {"service": "nginx"}
    assert validate_task("restart_service", {"service": "SQLSERVERAGENT"})
    assert validate_task("restart_service", {"service": "postgresql@15-main"})


def test_parameters_are_stripped():
    assert validate_task("restart_service", {"service": "  nginx  "}) == {"service": "nginx"}


def test_missing_required_parameter():
    with pytest.raises(TaskValidationError, match="missing required parameter"):
        validate_task("restart_service", {})


def test_task_without_parameters():
    assert validate_task("docker_ps", None) == {}
    assert validate_task("check_disk_space", {}) == {}


def test_defaults_are_applied():
    assert validate_task("clear_temp_files", {}) == {"older_than_days": 7}
    assert validate_task("rotate_logs", {"target": "app"}) == {
        "target": "app",
        "keep_days": 14,
    }


def test_integer_parameters_are_coerced():
    assert validate_task("clear_temp_files", {"older_than_days": "30"}) == {
        "older_than_days": 30
    }


def test_non_numeric_integer_is_rejected():
    with pytest.raises(TaskValidationError, match="must be an integer"):
        validate_task("clear_temp_files", {"older_than_days": "many"})


def test_choices_are_enforced():
    assert validate_task("database_backup", {"engine": "postgresql", "database": "app"})
    with pytest.raises(TaskValidationError, match="must be one of"):
        validate_task("database_backup", {"engine": "oracle", "database": "app"})


def test_non_string_parameter_is_rejected():
    with pytest.raises(TaskValidationError, match="must be a string"):
        validate_task("restart_service", {"service": ["nginx"]})


def test_path_key_parameters_reject_paths():
    assert validate_task("rotate_logs", {"target": "app_logs"})["target"] == "app_logs"
    with pytest.raises(TaskValidationError):
        validate_task("rotate_logs", {"target": "/var/log"})


def test_dangerous_tasks_are_flagged():
    dangerous = {task.key for task in list_task_definitions() if task.dangerous}
    assert {"restart_service", "stop_service", "restart_docker_container"} <= dangerous


def test_get_task_definition_raises_for_unknown_keys():
    with pytest.raises(TaskValidationError):
        get_task_definition("nope")
    assert get_task_definition("docker_ps").display_name


def test_catalog_is_sorted_and_complete():
    keys = [task.key for task in list_task_definitions()]
    assert keys == sorted(keys)
    assert len(keys) == len(TASK_CATALOG)
