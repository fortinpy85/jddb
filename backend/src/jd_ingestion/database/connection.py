from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from ..database.models import Base
from typing import (
    AsyncGenerator,
    Iterator,
)

from ..config import settings
from ..utils.logging import get_logger

logger = get_logger(__name__)

__all__ = [
    "async_engine",
    "AsyncSessionLocal",
    "sync_engine",
    "SessionLocal",
    "Base",
    "configure_mappers",
    "get_async_session",
    "async_session_context",
    "get_sync_session",
    "get_db",
]


sync_engine = create_engine(
    settings.database.sync_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=settings.database.pool_size,
    max_overflow=settings.database.max_overflow,
    pool_recycle=settings.database.pool_recycle,
    pool_timeout=settings.database.pool_timeout,
)

async_engine = create_async_engine(
    settings.database.url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=settings.database.pool_size,
    max_overflow=settings.database.max_overflow,
    pool_recycle=settings.database.pool_recycle,
    pool_timeout=settings.database.pool_timeout,
    connect_args={
        "server_settings": {
            "application_name": "jd_ingestion_engine",
            "jit": "off",  # Disable JIT for faster simple queries
        }
    },
)

SessionLocal = sessionmaker(
    bind=sync_engine,
    autocommit=False,
    autoflush=False,
)

AsyncSessionLocal = sessionmaker(
    async_engine, class_=AsyncSession, expire_on_commit=False
)


def configure_mappers() -> None:
    """Ensure all model mappers are properly configured."""
    try:
        from sqlalchemy.orm import configure_mappers

        configure_mappers()
    except RuntimeError as e:
        # If configure_mappers fails, it's likely already configured
        logger.debug(f"Mapper configuration skipped (likely already configured): {e}")


# Async context manager version (for direct use with async with)
@asynccontextmanager
async def async_session_context() -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for database sessions. Use with 'async with'."""
    async with AsyncSessionLocal() as session:
        yield session


# Dependency injection version (for FastAPI Depends())
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for async database sessions. Use with Depends()."""
    async with AsyncSessionLocal() as session:
        yield session


def get_sync_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def get_db() -> Iterator[Session]:
    yield from get_sync_session()
