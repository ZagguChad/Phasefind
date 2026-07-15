"""
Database — SQLAlchemy 2.0 Async Engine & Session
=================================================

Provides:
- An async SQLAlchemy engine backed by ``aiosqlite``.
- An async session factory (``async_sessionmaker``).
- A declarative ``Base`` for ORM models.
- A ``create_tables()`` coroutine that idempotently creates all tables.
- A FastAPI-compatible ``get_db()`` dependency that yields sessions.

All configuration is drawn from :pymod:`app.config`.
"""

from __future__ import annotations

import logging
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Declarative base
# ---------------------------------------------------------------------------

class Base(DeclarativeBase):
    """Shared declarative base for all ORM models.

    All model classes should inherit from this base so that
    ``create_tables()`` can discover and create their tables.
    """
    pass


# ---------------------------------------------------------------------------
# Engine & session factory (module-level singletons)
# ---------------------------------------------------------------------------

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _get_engine(settings: Settings | None = None) -> AsyncEngine:
    """Return (or create) the global async engine.

    Parameters
    ----------
    settings : Settings, optional
        Override settings; falls back to the global singleton.

    Returns
    -------
    AsyncEngine
    """
    global _engine
    if _engine is None:
        cfg = settings or get_settings()
        _engine = create_async_engine(
            cfg.sqlite_url,
            echo=cfg.debug,
            pool_pre_ping=True,
            connect_args={"check_same_thread": False},
        )
        logger.info("Async engine created — url=%s", cfg.sqlite_url)
    return _engine


def _get_session_factory(
    settings: Settings | None = None,
) -> async_sessionmaker[AsyncSession]:
    """Return (or create) the global async session factory.

    Parameters
    ----------
    settings : Settings, optional
        Override settings.

    Returns
    -------
    async_sessionmaker[AsyncSession]
    """
    global _session_factory
    if _session_factory is None:
        engine = _get_engine(settings)
        _session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        logger.info("Async session factory created")
    return _session_factory


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def create_tables(settings: Settings | None = None) -> None:
    """Create all tables defined by :class:`Base` subclasses.

    This is safe to call multiple times — existing tables are not
    modified.

    Parameters
    ----------
    settings : Settings, optional
        Override settings.
    """
    engine = _get_engine(settings)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created / verified")


async def get_db(
    settings: Settings | None = None,
) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session.

    The session is automatically committed on success and rolled back
    on exception.  It is always closed when the request finishes.

    Usage::

        @router.get("/items")
        async def list_items(db: AsyncSession = Depends(get_db)):
            ...

    Yields
    ------
    AsyncSession
    """
    factory = _get_session_factory(settings)
    session = factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def dispose_engine() -> None:
    """Dispose the async engine (for clean shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        logger.info("Database engine disposed")
        _engine = None
        _session_factory = None
