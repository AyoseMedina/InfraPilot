"""Database engine and session management.

The engine is created lazily so that tests can point ``INFRAPILOT_DATABASE_URL``
at an in-memory SQLite database before the application is imported.
"""

from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from api.config import get_settings
from api.models.base import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _create_engine(url: str, echo: bool = False) -> Engine:
    """Create an engine with the right options for the configured backend."""
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        # ``:memory:`` databases must share a single connection or every session
        # would see an empty schema.
        if ":memory:" in url or url.endswith("sqlite://"):
            engine = create_engine(
                url,
                echo=echo,
                connect_args=connect_args,
                poolclass=StaticPool,
                future=True,
            )
        else:
            engine = create_engine(
                url, echo=echo, connect_args=connect_args, future=True
            )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _record):  # pragma: no cover - trivial
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(url, echo=echo, pool_pre_ping=True, future=True)


def get_engine() -> Engine:
    """Return (and lazily build) the process-wide engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = _create_engine(settings.database_url, echo=settings.db_echo)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return (and lazily build) the process-wide session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False
        )
    return _session_factory


def reset_engine() -> None:
    """Dispose the engine and forget the session factory (used by tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def init_db() -> None:
    """Create every table declared on :class:`Base`."""
    import api.models  # noqa: F401  (ensure all models are registered)

    Base.metadata.create_all(bind=get_engine())


def drop_db() -> None:
    """Drop every table (used by tests and the reset script)."""
    import api.models  # noqa: F401

    Base.metadata.drop_all(bind=get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Context manager providing a transactional session."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
