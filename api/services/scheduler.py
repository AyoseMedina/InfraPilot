"""In-process background scheduler.

InfraPilot runs its periodic work (offline detection, endpoint checks, stale
job expiry, metric retention) on a plain asyncio task so a single container is
enough to get started. A Redis-backed worker can be plugged in later without
changing the callers: ``run_maintenance_cycle`` is a pure function of a session.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import Session

from api.config import get_settings
from api.database import session_scope
from api.services import alert_engine, automation_service, check_service, metric_service

logger = logging.getLogger("infrapilot.scheduler")


def run_maintenance_cycle(db: Session) -> dict[str, int]:
    """Run one full maintenance pass and return what it did."""
    offline = alert_engine.evaluate_offline_servers(db)
    checks_run, check_eval = check_service.run_all_active(db)
    expired = automation_service.expire_stale_executions(db)
    purged = metric_service.purge_old_metrics(db)
    db.commit()

    return {
        "offline_alerts_opened": len(offline.opened),
        "checks_run": checks_run,
        "check_alerts_opened": len(check_eval.opened),
        "check_alerts_resolved": len(check_eval.resolved),
        "executions_expired": expired,
        "metrics_purged": purged,
    }


class BackgroundScheduler:
    """Runs :func:`run_maintenance_cycle` on a fixed interval."""

    def __init__(self, interval_seconds: int | None = None) -> None:
        settings = get_settings()
        self.interval = interval_seconds or settings.scheduler_interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                await asyncio.to_thread(self._cycle)
            except Exception:  # pragma: no cover - defensive
                logger.exception("maintenance cycle failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval)
            except TimeoutError:
                continue

    @staticmethod
    def _cycle() -> None:
        with session_scope() as db:
            outcome = run_maintenance_cycle(db)
        if any(outcome.values()):
            logger.info("maintenance cycle: %s", outcome)

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop(), name="infrapilot-scheduler")
        logger.info("background scheduler started (every %ss)", self.interval)

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # pragma: no cover
                pass
            self._task = None
        logger.info("background scheduler stopped")
