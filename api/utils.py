"""Small shared helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import PlainSerializer


def utcnow() -> datetime:
    """Naive UTC timestamp.

    InfraPilot stores every timestamp as naive UTC so that comparisons behave
    identically on SQLite and PostgreSQL. Serialisation adds the ``Z`` suffix.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def as_naive_utc(value: datetime) -> datetime:
    """Normalise a datetime to naive UTC."""
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def iso_utc(value: datetime) -> str:
    """Render a datetime as an ISO-8601 UTC string ending in ``Z``."""
    return as_naive_utc(value).isoformat(timespec="seconds") + "Z"


def seconds_since(value: datetime | None) -> float | None:
    """Seconds elapsed between ``value`` and now, or ``None``."""
    if value is None:
        return None
    return (utcnow() - as_naive_utc(value)).total_seconds()


def minutes_ago(minutes: int) -> datetime:
    return utcnow() - timedelta(minutes=minutes)


UTCDateTime = Annotated[datetime, PlainSerializer(iso_utc, return_type=str)]
"""Pydantic annotation that serialises datetimes as ``...Z`` UTC strings."""


def humanize_seconds(seconds: float | None) -> str:
    """Render an elapsed duration in a compact, human readable form."""
    if seconds is None:
        return "never"
    seconds = int(max(seconds, 0))
    if seconds < 60:
        return f"{seconds} seconds ago"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minutes ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hours ago"
    return f"{hours // 24} days ago"


def format_uptime(seconds: int | float | None) -> str:
    """Render an uptime value as ``Xd Yh Zm``."""
    if seconds is None:
        return "unknown"
    seconds = int(max(seconds, 0))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
