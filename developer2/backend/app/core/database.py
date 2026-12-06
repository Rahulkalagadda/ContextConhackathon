"""Isolated SQLite database connection and session management for Developer 2."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base SQLAlchemy declarative class for Developer 2 tables."""


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured appropriately for SQLite."""
    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {"future": True}

    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if database_url.endswith(":memory:"):
            engine_kwargs["poolclass"] = StaticPool

    return create_engine(database_url, connect_args=connect_args, **engine_kwargs)


_default_engine: Engine | None = None
_default_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the singleton SQLAlchemy engine, creating it on first use."""
    global _default_engine
    if _default_engine is None:
        settings = get_settings()
        _default_engine = build_engine(settings.database_url)
    return _default_engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Return a configured sessionmaker bound to the active engine."""
    global _default_session_factory
    if engine is not None:
        return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    if _default_session_factory is None:
        _default_session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _default_session_factory


def reset_engine_state() -> None:
    """Dispose cached engine/sessionmaker (primarily used in tests)."""
    global _default_engine, _default_session_factory
    if _default_engine is not None:
        _default_engine.dispose()
    _default_engine = None
    _default_session_factory = None


def init_db(engine: Engine | None = None) -> None:
    """Create all Developer 2 database tables if they do not already exist."""
    import app.models.entities  # noqa: F401  Ensure ORM models are registered on Base.metadata

    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)


def check_db_connection(session: Session) -> bool:
    """Verify database connectivity by executing a trivial SQLite query."""
    result = session.execute(text("SELECT 1")).scalar()
    return result == 1


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
