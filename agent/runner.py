"""Safe subprocess execution for the agent.

Every command is executed as an argument vector with ``shell=False``. There is
no code path in InfraPilot that passes a user supplied string to a shell.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass

logger = logging.getLogger("infrapilot.agent.runner")

DEFAULT_TIMEOUT = 120


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    @property
    def text(self) -> str:
        return (self.stdout or self.stderr).strip()


#: A callable with the same signature as :func:`run_command`; tests inject fakes.
Runner = Callable[..., CommandResult]


def run_command(
    args: Sequence[str],
    timeout: int = DEFAULT_TIMEOUT,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> CommandResult:
    """Run ``args`` and capture its output, never raising on failure."""
    if not args:
        return CommandResult(1, "", "empty command")

    logger.debug("running command: %s", " ".join(args))
    try:
        completed = subprocess.run(  # noqa: S603 - argv form, shell=False
            list(args),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
            shell=False,
            check=False,
        )
    except FileNotFoundError:
        return CommandResult(127, "", f"command not found: {args[0]}")
    except subprocess.TimeoutExpired:
        return CommandResult(124, "", f"command timed out after {timeout}s", timed_out=True)
    except OSError as exc:  # pragma: no cover - platform specific
        return CommandResult(1, "", str(exc))

    return CommandResult(
        completed.returncode, completed.stdout or "", completed.stderr or ""
    )


def which(program: str) -> str | None:
    """Locate an executable on PATH."""
    return shutil.which(program)
