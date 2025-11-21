"""
Test configuration and fixtures for the JDDB backend tests.
"""

import sys
import os
from unittest.mock import Mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

# Mock missing modules and functions BEFORE importing the app
sys.modules["jd_ingestion.core.file_discovery"] = Mock()
sys.modules["jd_ingestion.processors.content_processor"] = Mock()
sys.modules["jd_ingestion.services.embedding_service"] = Mock()
sys.modules["jd_ingestion.tasks.celery_app"] = Mock(celery_app=Mock())

# Import order: Mocks must be set up before imports - ruff: noqa: E402
import pytest  # noqa: E402
from typing import AsyncGenerator  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from httpx import AsyncClient  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from jd_ingestion.api.main import app  # noqa: E402
from jd_ingestion.database.connection import get_async_session, get_db  # noqa: E402
from jd_ingestion.database.models import Base  # noqa: E402
from jd_ingestion.auth.api_key import get_api_key  # noqa: E402


@pytest.fixture(scope="session")
def test_db_url() -> str:
    """Create a test database URL."""
    return "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def test_sync_db_url() -> str:
    """Create a test sync database URL."""
    return "sqlite:///:memory:"


@pytest.fixture(scope="function")
async def async_engine(test_db_url):
    """Create test async database engine."""
    engine = create_async_engine(test_db_url, echo=False, pool_pre_ping=True)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Properly dispose of the engine
    await engine.dispose()


@pytest.fixture
def sync_engine(test_sync_db_url):
    """Create test sync database URL."""
    engine = create_engine(test_sync_db_url, echo=False)
    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


@pytest.fixture
async def async_session(async_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test async database session with automatic rollback for test isolation."""
    async_session_factory = sessionmaker(
        async_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session_factory() as session:
        yield session
        # Rollback any uncommitted changes to prevent test data leakage
        await session.rollback()
        await session.close()


@pytest.fixture
def sync_session(sync_engine):
    """Create test sync database session."""
    Session = sessionmaker(bind=sync_engine)
    session = Session()

    yield session

    session.close()


@pytest.fixture
def test_session():
    """Provide access to the test database session."""
    # Use in-memory database for sync tests
    from sqlalchemy import (
        create_engine,
    )
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    # Use the actual Base from models to include all tables
    sync_engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # Create all tables using the actual Base metadata (includes data_quality_metrics)
    Base.metadata.create_all(sync_engine)

    Session = sessionmaker(bind=sync_engine)
    test_session = Session()

    # Import actual models instead of creating test-specific ones
    from jd_ingestion.database.models import JobDescription, JobSection, JobMetadata

    yield test_session, JobDescription, JobSection, JobMetadata

    test_session.close()


@pytest.fixture
def test_client(test_session):
    """Create test client with database override for sync tests."""
    session, JobDescription, JobSection, JobMetadata = test_session

    # No need to mock models - we're using the real ones now

    # Enhanced async wrapper for the sync session
    class AsyncSessionWrapper:
        def __init__(self, sync_session):
            self.sync_session = sync_session

        async def execute(self, statement):
            result = self.sync_session.execute(statement)
            return result

        async def commit(self):
            return self.sync_session.commit()

        async def rollback(self):
            return self.sync_session.rollback()

        async def refresh(self, instance):
            return self.sync_session.refresh(instance)

        def add(self, instance):
            return self.sync_session.add(instance)

        def add_all(self, instances):
            return self.sync_session.add_all(instances)

        async def close(self):
            return self.sync_session.close()

        def query(self, *args, **kwargs):
            return self.sync_session.query(*args, **kwargs)

        def get(self, entity, ident):
            return self.sync_session.get(entity, ident)

        def scalar(self, statement):
            return self.sync_session.scalar(statement)

    async_wrapper = AsyncSessionWrapper(session)

    def override_get_async_session():
        return async_wrapper

    def override_get_db():
        yield session

    def override_get_api_key():
        """Override API key validation for tests."""
        return "test-api-key"

    app.dependency_overrides[get_async_session] = override_get_async_session
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_api_key] = override_get_api_key

    # Override configure_mappers to prevent loading JSONB models
    from jd_ingestion.database import connection

    original_configure_mappers = connection.configure_mappers

    def test_configure_mappers():
        """Test version that doesn't configure JSONB models."""
        pass

    connection.configure_mappers = test_configure_mappers

    with TestClient(app) as client:
        yield client

    # Restore original configure_mappers function
    connection.configure_mappers = original_configure_mappers
    app.dependency_overrides.clear()


@pytest.fixture
async def async_client(async_session):
    """Create async test client with service dependency overrides."""
    from httpx import ASGITransport
    import asyncio

    # Create a wrapper that returns the session directly
    async def override_get_async_session():
        return async_session

    def override_get_api_key():
        """Override API key validation for tests."""
        return "test-api-key"

    # Override database and auth dependencies
    app.dependency_overrides[get_async_session] = override_get_async_session
    app.dependency_overrides[get_api_key] = override_get_api_key

    # Import all service dependency functions
    try:
        from jd_ingestion.api.endpoints.saved_searches import get_saved_search_service
        from jd_ingestion.api.endpoints.rate_limits import get_rate_limiting_service
        from jd_ingestion.api.endpoints.analysis import get_job_analysis_service
        from jd_ingestion.api.endpoints.analytics import (
            get_analytics_service,
            get_search_analytics_service,
        )

        # Create mock services with complete response structures
        from datetime import datetime

        # Create a complete mock saved search object
        mock_search_data = MagicMock()
        mock_search_data.id = 1
        mock_search_data.name = "Test Search"
        mock_search_data.description = "Test Description"
        mock_search_data.user_id = "test-user"
        mock_search_data.session_id = "test-session"
        mock_search_data.search_query = "test query"
        mock_search_data.search_type = "text"
        mock_search_data.search_filters = {}
        mock_search_data.is_public = False
        mock_search_data.is_favorite = False
        mock_search_data.search_metadata = {}
        mock_search_data.created_at = datetime.now()
        mock_search_data.updated_at = datetime.now()
        mock_search_data.last_used = None
        mock_search_data.use_count = 0
        mock_search_data.last_result_count = None
        mock_search_data.last_execution_time_ms = None

        mock_saved_search = MagicMock()
        mock_saved_search.create_saved_search = AsyncMock(return_value=mock_search_data)
        mock_saved_search.get_saved_search = AsyncMock(return_value=mock_search_data)
        mock_saved_search.list_saved_searches = AsyncMock(return_value=([], 0))
        mock_saved_search.update_saved_search = AsyncMock(return_value=mock_search_data)
        mock_saved_search.delete_saved_search = AsyncMock(return_value=mock_search_data)
        mock_saved_search.execute_saved_search = AsyncMock(
            return_value=mock_search_data
        )
        mock_saved_search.get_popular_public_searches = AsyncMock(return_value=[])

        mock_rate_limiting = MagicMock()
        mock_rate_limiting.check_rate_limit = AsyncMock(return_value=True)
        mock_rate_limiting.record_usage = AsyncMock(return_value={"success": True})
        mock_rate_limiting.get_usage_stats = AsyncMock(
            return_value={"total_requests": 100}
        )
        mock_rate_limiting.get_cost_optimization = AsyncMock(
            return_value={"recommendations": []}
        )
        mock_rate_limiting.update_rate_limit = AsyncMock(return_value={"success": True})
        mock_rate_limiting.list_services = AsyncMock(
            return_value=[{"service": "openai"}]
        )
        mock_rate_limiting.health_check = AsyncMock(return_value={"status": "healthy"})

        mock_job_analysis = MagicMock()
        mock_job_analysis.compare_jobs = AsyncMock(
            return_value={"comparison": {"similarity_score": 0.85}}
        )
        mock_job_analysis.analyze_skill_gap = AsyncMock(
            return_value={"gap_analysis": {}}
        )
        mock_job_analysis.get_career_recommendations = AsyncMock(
            return_value={"recommendations": []}
        )

        mock_analytics = MagicMock()
        mock_analytics.track_activity = AsyncMock(return_value={"success": True})
        mock_analytics.track_ai_usage = AsyncMock(return_value={"success": True})
        mock_analytics.get_usage_statistics = AsyncMock(
            return_value={"total_searches": 100}
        )
        mock_analytics.get_search_patterns = AsyncMock(return_value=[])
        mock_analytics.get_performance_metrics = AsyncMock(return_value={})

        mock_search_analytics = MagicMock()
        mock_search_analytics.start_search_session = AsyncMock(
            return_value="session-123"
        )
        mock_search_analytics.record_search = AsyncMock()
        mock_search_analytics.log_search = AsyncMock()

        # Override service dependencies
        app.dependency_overrides[get_saved_search_service] = lambda: mock_saved_search
        app.dependency_overrides[get_rate_limiting_service] = lambda: mock_rate_limiting
        app.dependency_overrides[get_job_analysis_service] = lambda: mock_job_analysis
        app.dependency_overrides[get_analytics_service] = lambda: mock_analytics
        app.dependency_overrides[get_search_analytics_service] = (
            lambda: mock_search_analytics
        )
    except ImportError:
        # Service not available, skip override
        pass

    # Modern httpx API requires ASGITransport
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")

    try:
        yield client
    finally:
        # Ensure proper cleanup even if event loop is closing
        try:
            await client.aclose()
        except (RuntimeError, asyncio.CancelledError):
            # Event loop already closed, ignore cleanup errors
            pass
        app.dependency_overrides.clear()


@pytest.fixture
def temp_data_dir():
    """Create temporary directory for test data."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def sample_job_description_text():
    """Sample job description text for testing."""
    return """
    GENERAL ACCOUNTABILITY

    Under the direction of the Director General, responsible for managing and directing a comprehensive business analysis program to support strategic planning and operational effectiveness across the organization.

    ORGANIZATION STRUCTURE

    Reports to: Director General, Strategic Planning
    Supervises: 12 FTE (Business Analysts, Senior Analysts)
    Budget Authority: $2.3M annually

    SPECIFIC ACCOUNTABILITIES

    • Lead strategic business analysis initiatives
    • Develop comprehensive analytical frameworks
    • Manage stakeholder relationships
    • Provide executive reporting and recommendations
    """


@pytest.fixture
def sample_job_data():
    """Sample job description data for testing."""
    return {
        "job_number": "103249",
        "title": "Director, Business Analysis",
        "classification": "EX-01",
        "language": "EN",
        "file_path": "/test/path/job.txt",
        "raw_content": "Test job description content",
    }


@pytest.fixture
def mock_openai_response():
    """Mock OpenAI API response for testing."""
    return {
        "object": "list",
        "data": [
            {
                "object": "embedding",
                "embedding": [0.1] * 1536,  # Mock embedding vector
                "index": 0,
            }
        ],
        "model": "text-embedding-ada-002",
        "usage": {"prompt_tokens": 10, "total_tokens": 10},
    }


@pytest.fixture
def test_settings(monkeypatch):
    """Override settings for testing using monkeypatch."""
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("DATABASE_SYNC_URL", "sqlite:///:memory:")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.setenv("ENVIRONMENT", "test")

    # Re-import settings after monkeypatching env vars to ensure they are reloaded
    from jd_ingestion.config.settings import Settings

    return Settings()


@pytest.fixture
def sample_file_content():
    """Sample file content for upload testing."""
    return b"This is a test job description file content for testing purposes."


@pytest.fixture
def cleanup_test_files():
    """Cleanup fixture to remove test files."""
    created_files = []

    def track_file(file_path: Path):
        created_files.append(file_path)
        return file_path

    yield track_file

    # Cleanup
    for file_path in created_files:
        if file_path.exists():
            file_path.unlink()


# Service Mocking Fixtures for Tests
from unittest.mock import AsyncMock, MagicMock  # noqa: E402

# NOTE: Old-style service mock fixtures removed to avoid conflicts with
# modern dependency override pattern. Individual test files should create
# their own mocks using app.dependency_overrides[get_service_function] pattern.
# See test_rate_limits_endpoints.py and test_translation_memory_endpoints.py
# for correct implementation examples.
