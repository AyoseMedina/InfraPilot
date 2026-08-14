"""Local HTTP / TCP probes available to the agent.

Thin wrapper over :mod:`api.services.checks` so the agent can verify endpoints
that are only reachable from inside the monitored network.
"""

from __future__ import annotations

from api.services.checks import CheckOutcome, http_check, tcp_check

__all__ = ["CheckOutcome", "http_check", "tcp_check", "probe"]


def probe(target: str, port: int | None = None, timeout: float = 5.0) -> CheckOutcome:
    """Probe ``target`` with HTTP when it looks like a URL, TCP otherwise."""
    if target.lower().startswith(("http://", "https://")):
        return http_check(target, timeout=timeout)
    if port is None:
        if ":" in target:
            host, _, raw_port = target.rpartition(":")
            try:
                return tcp_check(host, int(raw_port), timeout=timeout)
            except ValueError:
                return CheckOutcome(False, error=f"invalid port in target: {target!r}")
        return CheckOutcome(False, error="a port is required for TCP probes")
    return tcp_check(target, port, timeout=timeout)
