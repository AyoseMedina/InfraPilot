"""HTTP and TCP availability checks.

These primitives are used by the API scheduler and reused by the agent, so they
must stay dependency-light and never raise.
"""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_TIMEOUT = 5.0
USER_AGENT = "InfraPilot-Check/1.0"


@dataclass(frozen=True)
class CheckOutcome:
    is_up: bool
    latency_ms: float | None = None
    status_code: int | None = None
    error: str | None = None


def http_check(
    url: str, expected_status: int = 200, timeout: float = DEFAULT_TIMEOUT
) -> CheckOutcome:
    """Perform an HTTP GET and compare the status code."""
    if not url.lower().startswith(("http://", "https://")):
        return CheckOutcome(False, error="url must start with http:// or https://")

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            latency = (time.perf_counter() - started) * 1000
            status = int(response.status)
    except urllib.error.HTTPError as exc:
        latency = (time.perf_counter() - started) * 1000
        status = int(exc.code)
        if status == expected_status:
            return CheckOutcome(True, round(latency, 2), status)
        return CheckOutcome(False, round(latency, 2), status, f"HTTP {status}")
    except (TimeoutError, urllib.error.URLError, OSError, ValueError) as exc:
        latency = (time.perf_counter() - started) * 1000
        return CheckOutcome(False, round(latency, 2), None, str(exc)[:200])

    if status != expected_status:
        return CheckOutcome(False, round(latency, 2), status, f"HTTP {status}")
    return CheckOutcome(True, round(latency, 2), status)


def tcp_check(host: str, port: int, timeout: float = DEFAULT_TIMEOUT) -> CheckOutcome:
    """Try to open a TCP connection to ``host:port``."""
    if not host:
        return CheckOutcome(False, error="host is required")
    if not 1 <= int(port) <= 65535:
        return CheckOutcome(False, error="port must be between 1 and 65535")

    started = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            latency = (time.perf_counter() - started) * 1000
            return CheckOutcome(True, round(latency, 2))
    except OSError as exc:
        latency = (time.perf_counter() - started) * 1000
        return CheckOutcome(False, round(latency, 2), None, str(exc)[:200])
