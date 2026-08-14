"""HTTP client the agent uses to talk to the InfraPilot API.

Built on the standard library so an agent can be dropped onto a server without
installing anything beyond ``psutil``.
"""

from __future__ import annotations

import json
import logging
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("infrapilot.agent.client")


class ApiError(RuntimeError):
    """Raised when the API rejects a request or is unreachable."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ApiResponse:
    status_code: int
    payload: Any


class InfraPilotClient:
    """Minimal JSON client with agent-token authentication."""

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 10.0,
        verify_tls: bool = True,
        opener: Any | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.verify_tls = verify_tls
        self._opener = opener

    # -- plumbing ---------------------------------------------------------
    def _context(self) -> ssl.SSLContext | None:
        if self.verify_tls or not self.base_url.startswith("https://"):
            return None
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context

    def _request(self, method: str, path: str, body: Any | None = None) -> ApiResponse:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")
        request.add_header("X-Agent-Token", self.token)

        opener = self._opener or urllib.request.urlopen
        kwargs: dict[str, Any] = {"timeout": self.timeout}
        context = self._context()
        if context is not None:
            kwargs["context"] = context

        try:
            with opener(request, **kwargs) as response:
                raw = response.read().decode("utf-8") if response.length != 0 else ""
                status = int(response.status)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("detail", detail)
            except (json.JSONDecodeError, AttributeError):
                pass
            raise ApiError(f"{method} {url} failed: {detail}", exc.code) from exc
        except urllib.error.URLError as exc:
            raise ApiError(f"{method} {url} failed: {exc.reason}") from exc
        except OSError as exc:
            raise ApiError(f"{method} {url} failed: {exc}") from exc

        payload = json.loads(raw) if raw.strip() else None
        return ApiResponse(status, payload)

    # -- API surface ------------------------------------------------------
    def send_report(self, report: dict[str, Any]) -> dict[str, Any]:
        """POST /api/v1/agent/report"""
        return self._request("POST", "/api/v1/agent/report", report).payload or {}

    def fetch_jobs(self, limit: int = 5) -> list[dict[str, Any]]:
        """GET /api/v1/agent/jobs"""
        payload = self._request("GET", f"/api/v1/agent/jobs?limit={limit}").payload
        return payload or []

    def submit_job_result(self, execution_id: int, result: dict[str, Any]) -> dict[str, Any]:
        """POST /api/v1/agent/jobs/{id}/result"""
        return (
            self._request(
                "POST", f"/api/v1/agent/jobs/{execution_id}/result", result
            ).payload
            or {}
        )
