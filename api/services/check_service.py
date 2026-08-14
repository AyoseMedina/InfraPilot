"""Persistence layer around HTTP/TCP endpoint checks."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import CheckType, EndpointCheck
from api.services import alert_engine, checks
from api.services.alert_engine import EvaluationResult
from api.utils import utcnow


def run_check(check: EndpointCheck) -> checks.CheckOutcome:
    """Execute a single check without touching the database."""
    if check.check_type == CheckType.HTTP:
        return checks.http_check(
            check.target, check.expected_status, check.timeout_seconds
        )
    return checks.tcp_check(check.target, check.port or 0, check.timeout_seconds)


def apply_outcome(
    db: Session, check: EndpointCheck, outcome: checks.CheckOutcome
) -> EvaluationResult:
    """Store a check result and let the alert engine react to it."""
    check.is_up = outcome.is_up
    check.last_latency_ms = outcome.latency_ms
    check.last_error = outcome.error
    check.last_checked_at = utcnow()
    db.flush()
    return alert_engine.evaluate_endpoint_check(db, check, outcome.is_up, outcome.error)


def run_and_store(db: Session, check: EndpointCheck) -> tuple[checks.CheckOutcome, EvaluationResult]:
    outcome = run_check(check)
    evaluation = apply_outcome(db, check, outcome)
    return outcome, evaluation


def run_all_active(db: Session) -> tuple[int, EvaluationResult]:
    """Run every active check; returns how many ran plus the alert changes."""
    stmt = select(EndpointCheck).where(EndpointCheck.is_active.is_(True))
    active = db.execute(stmt).scalars().all()
    evaluation = EvaluationResult()
    for check in active:
        _, result = run_and_store(db, check)
        evaluation.merge(result)
    return len(active), evaluation
