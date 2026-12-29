from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_async_engine: AsyncEngine | None = None
_async_session_factory: async_sessionmaker[AsyncSession] | None = None
_sync_engine = None
_sync_session_factory: sessionmaker[Session] | None = None


def get_async_engine() -> AsyncEngine:
    global _async_engine
    if _async_engine is None:
        settings = get_settings()
        kwargs: dict = {"pool_pre_ping": True}
        if not settings.database_url.startswith("sqlite"):
            kwargs["pool_size"] = 10
            kwargs["max_overflow"] = 20
        _async_engine = create_async_engine(settings.database_url, **kwargs)
    return _async_engine


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    global _async_session_factory
    if _async_session_factory is None:
        _async_session_factory = async_sessionmaker(get_async_engine(), expire_on_commit=False)
    return _async_session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    factory = get_async_session_factory()
    async with factory() as session:
        yield session


def get_sync_engine():
    global _sync_engine
    if _sync_engine is None:
        settings = get_settings()
        kwargs: dict = {"pool_pre_ping": True}
        if not settings.resolved_sync_database_url.startswith("sqlite"):
            kwargs["pool_size"] = 5
            kwargs["max_overflow"] = 10
        _sync_engine = create_engine(settings.resolved_sync_database_url, **kwargs)
    return _sync_engine


@contextmanager
def sync_session_scope() -> Iterator[Session]:
    global _sync_session_factory
    if _sync_session_factory is None:
        _sync_session_factory = sessionmaker(get_sync_engine(), expire_on_commit=False)
    session = _sync_session_factory()
    try:
        yield session
    finally:
        session.close()


def reset_engines() -> None:
    """Used by test harnesses when swapping database URLs."""
    global _async_engine, _async_session_factory, _sync_engine, _sync_session_factory
    _async_engine = None
    _async_session_factory = None
    _sync_engine = None
    _sync_session_factory = None
