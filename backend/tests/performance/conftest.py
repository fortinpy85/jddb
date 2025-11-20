"""
Performance test configuration.

Uses real PostgreSQL database for testing search features that require
PostgreSQL-specific functionality (full-text search, pgvector, etc.)
"""

import pytest
import os
from pathlib import Path
from dotenv import load_dotenv
from unittest.mock import AsyncMock, Mock, patch
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

# Load test environment variables
test_env_path = Path(__file__).parent.parent.parent / ".env.test"
load_dotenv(test_env_path)


@pytest.fixture(scope="session", autouse=True)
def load_test_env():
    """Load test environment variables for all performance tests."""
    # Verify test database connection settings are loaded
    db_url = os.getenv("DATABASE_URL")
    if not db_url or "jd_ingestion_test" not in db_url:
        raise RuntimeError(
            "Test database not configured correctly. "
            f"Expected DATABASE_URL with 'jd_ingestion_test', got: {db_url}"
        )

    print(f"\nUsing test database: {db_url}")
    return True


@pytest.fixture(scope="session")
def async_engine():
    """Create async engine for performance tests.

    Uses NullPool to avoid connection pooling issues with TestClient.
    TestClient creates a new event loop for each request, so pooled connections
    from one request cannot be reused in subsequent requests (event loop is closed).
    NullPool creates a new connection for each request and immediately disposes it.
    """
    db_url = os.getenv("DATABASE_URL")
    engine = create_async_engine(
        db_url,
        echo=False,
        poolclass=NullPool,  # No connection pooling - new connection per request
    )
    yield engine
    engine.sync_engine.dispose()


@pytest.fixture(scope="session")
def async_session_maker(async_engine):
    """Create session maker for performance tests."""
    return async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
def test_settings(monkeypatch):
    """Override settings for performance testing."""
    # Use the actual test database, not in-memory SQLite
    db_url = os.getenv("DATABASE_URL")
    db_sync_url = os.getenv("DATABASE_SYNC_URL")

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("DATABASE_SYNC_URL", db_sync_url)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.setenv("ENVIRONMENT", "test")

    from jd_ingestion.config.settings import Settings

    return Settings()


@pytest.fixture(autouse=True)
def mock_openai_embeddings():
    """Mock OpenAI embedding generation for all performance tests."""
    with patch("openai.AsyncOpenAI") as mock_client:
        # Create mock embedding response
        mock_response = Mock()
        mock_response.data = [Mock(embedding=[0.1] * 1536)]

        # Configure the mock client
        mock_instance = Mock()
        mock_instance.embeddings.create = AsyncMock(return_value=mock_response)
        mock_client.return_value = mock_instance

        yield mock_client
