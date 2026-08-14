"""Custom middleware: in-process rate limiting and request logging."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger("infrapilot.api")

#: Paths that must stay reachable even when a client is being throttled.
EXEMPT_PATHS = frozenset({"/health", "/docs", "/redoc", "/openapi.json"})


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window rate limiter keyed by client identity.

    Deliberately in-process: it protects a single API instance without adding a
    Redis dependency. Deployments running several replicas behind a load
    balancer should enforce limits at the ingress instead.
    """

    def __init__(self, app, max_requests: int = 300, window_seconds: int = 60) -> None:
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _client_key(self, request: Request) -> str:
        agent_token = request.headers.get("x-agent-token")
        if agent_token:
            return f"agent:{agent_token[:8]}"
        auth = request.headers.get("authorization")
        if auth:
            return f"jwt:{auth[-16:]}"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return f"ip:{forwarded.split(',')[0].strip()}"
        return f"ip:{request.client.host if request.client else 'unknown'}"

    def _allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        hits = self._hits[key]
        cutoff = now - self.window_seconds
        while hits and hits[0] < cutoff:
            hits.popleft()
        if len(hits) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - hits[0])))
            return False, retry_after
        hits.append(now)
        return True, 0

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)

        allowed, retry_after = self._allow(self._client_key(request))
        if not allowed:
            logger.warning("rate limit exceeded for %s", request.url.path)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded, slow down"},
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)


class RequestLogMiddleware(BaseHTTPMiddleware):
    """Log method, path, status and duration for every request."""

    async def dispatch(self, request: Request, call_next) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        logger.info(
            "%s %s -> %s (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response
