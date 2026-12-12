"""Database engine and session management."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# When DB_HOST is a Unix socket path (Cloud SQL on Cloud Run), pass it via
# connect_args so asyncpg connects through the socket (documented GCP pattern).
_connect_args: dict = {}
if settings.db_host:
    _connect_args["host"] = settings.db_host

engine = create_async_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    echo=False,
)

SessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False, eager_defaults=True
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that yields a session and closes it."""
    async with SessionLocal() as session:
        yield session
