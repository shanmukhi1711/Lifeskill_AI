"""Async SQLAlchemy engine, session factory, and RLS tenant context helpers."""

from collections.abc import AsyncGenerator
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Return lazily-initialized async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_pre_ping=True,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return lazily-initialized async session maker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def set_rls_user_context(session: AsyncSession, user_id: UUID | None) -> None:
    """Bind PostgreSQL session-local tenant context for Row-Level Security policies."""
    dialect = session.bind.dialect.name if session.bind else ""
    if dialect != "postgresql":
        return
    if user_id is None:
        await session.execute(text("RESET app.current_user_id"))
    else:
        # SET LOCAL cannot take a bind param directly in asyncpg; validate UUID strictly first.
        safe_uuid = str(UUID(str(user_id)))
        await session.execute(text(f"SET LOCAL app.current_user_id = '{safe_uuid}'"))


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session without an authenticated tenant context."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
