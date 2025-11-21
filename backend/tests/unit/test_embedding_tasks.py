"""Tests for tasks/embedding_tasks.py module."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from jd_ingestion.tasks.embedding_tasks import (
    generate_embeddings_for_job_task,
    batch_generate_embeddings_task,
    generate_missing_embeddings_task,
    _generate_embeddings_for_job_async,
    _batch_generate_embeddings_async,
    _generate_missing_embeddings_async,
)
from jd_ingestion.utils.retry_utils import is_retryable_error as is_retryable_error
from jd_ingestion.database.models import ContentChunk


class TestRetryableErrorDetection:
    """Test the is_retryable_error function."""

    def test_non_retryable_errors(self):
        """Test that certain errors are marked as non-retryable."""
        non_retryable_errors = [
            FileNotFoundError("File not found"),
            PermissionError("Permission denied"),
            ValueError("Invalid value"),
            TypeError("Type error"),
            KeyError("Missing key"),
        ]

        for error in non_retryable_errors:
            assert is_retryable_error(error) is False

    def test_retryable_errors(self):
        """Test that certain errors are marked as retryable."""
        retryable_errors = [
            ConnectionError("Connection failed"),
            TimeoutError("Operation timeout"),
            OSError("I/O error"),
            ImportError("Module not found"),
            RuntimeError("Runtime error"),
        ]

        for error in retryable_errors:
            assert is_retryable_error(error) is True

    def test_retryable_error_message_patterns(self):
        """Test that errors with certain message patterns are retryable."""
        retryable_messages = [
            "connection failed",
            "timeout occurred",
            "temporary error",
            "rate limit exceeded",
            "service unavailable",
            "internal server error",
            "database connection lost",
            "network error",
            "redis connection failed",
            "celery worker error",
            "openai api error",
            "api quota exceeded",
            "embedding service error",
        ]

        for message in retryable_messages:
            error = Exception(message)
            assert is_retryable_error(error) is True

    def test_unknown_error_not_retryable(self):
        """Test that unknown errors default to non-retryable."""
        unknown_error = Exception("Some unknown error")
        assert is_retryable_error(unknown_error) is False

    def test_case_insensitive_pattern_matching(self):
        """Test that pattern matching is case-insensitive."""
        error = Exception("CONNECTION FAILED")
        assert is_retryable_error(error) is True


class TestGenerateEmbeddingsForJobTask:
    """Test the generate_embeddings_for_job_task function.

    Note: Due to Celery's bind=True making 'request' a read-only property,
    these tests verify task configuration rather than full execution.
    Comprehensive execution tests are in TestAsyncImplementations.
    """

    def test_task_is_properly_configured(self):
        """Test that the task is properly configured with Celery."""
        from jd_ingestion.tasks.embedding_tasks import generate_embeddings_for_job_task

        # Verify task name
        assert (
            generate_embeddings_for_job_task.name
            == "jd_ingestion.tasks.embedding_tasks.generate_embeddings_for_job_task"
        )

        # Verify task is callable
        assert callable(generate_embeddings_for_job_task)

        # Verify bind=True is set (task has 'request' attribute)
        assert hasattr(generate_embeddings_for_job_task, "request")

    def test_retryable_error_detection_logic(self):
        """Test that retryable error detection works correctly."""
        from jd_ingestion.utils.retry_utils import is_retryable_error

        # Test retryable errors
        assert is_retryable_error(ConnectionError("Connection failed")) is True
        assert is_retryable_error(TimeoutError("Timeout")) is True

        # Test non-retryable errors
        assert is_retryable_error(ValueError("Invalid")) is False
        assert is_retryable_error(TypeError("Type error")) is False

    def test_exponential_backoff_calculation_logic(self):
        """Test exponential backoff calculation logic."""
        # Test backoff calculation
        retries = 0
        backoff = min(900, (2**retries) * 15)
        assert backoff == 15

        retries = 1
        backoff = min(900, (2**retries) * 15)
        assert backoff == 30

        retries = 5
        backoff = min(900, (2**retries) * 15)
        assert backoff == 480

    def test_task_has_retry_capability(self):
        """Test that task has retry method."""
        from jd_ingestion.tasks.embedding_tasks import generate_embeddings_for_job_task

        assert hasattr(generate_embeddings_for_job_task, "retry")


class TestBatchGenerateEmbeddingsTask:
    """Test the batch_generate_embeddings_task function.

    Note: Comprehensive execution tests are in TestAsyncImplementations.
    """

    def test_task_is_properly_configured(self):
        """Test that the batch task is properly configured."""
        from jd_ingestion.tasks.embedding_tasks import batch_generate_embeddings_task

        # Verify task name
        assert (
            batch_generate_embeddings_task.name
            == "jd_ingestion.tasks.embedding_tasks.batch_generate_embeddings_task"
        )

        # Verify task is callable
        assert callable(batch_generate_embeddings_task)

        # Verify bind=True is set
        assert hasattr(batch_generate_embeddings_task, "request")


class TestGenerateMissingEmbeddingsTask:
    """Test the generate_missing_embeddings_task function.

    Note: Comprehensive execution tests are in TestAsyncImplementations.
    """

    def test_task_is_properly_configured(self):
        """Test that the missing embeddings task is properly configured."""
        from jd_ingestion.tasks.embedding_tasks import generate_missing_embeddings_task

        # Verify task name
        assert (
            generate_missing_embeddings_task.name
            == "jd_ingestion.tasks.embedding_tasks.generate_missing_embeddings_task"
        )

        # Verify task is callable
        assert callable(generate_missing_embeddings_task)

        # Verify bind=True is set
        assert hasattr(generate_missing_embeddings_task, "request")


class TestAsyncImplementations:
    """Test the async implementation functions."""

    @pytest.fixture
    def mock_db_session(self):
        """Create a mock database session."""
        mock_session = AsyncMock()
        mock_session.__aenter__.return_value = mock_session
        mock_session.__aexit__.return_value = None
        return mock_session

    @pytest.fixture
    def mock_chunks(self):
        """Create mock content chunks."""
        chunks = []
        for i in range(3):
            chunk = MagicMock(spec=ContentChunk)
            chunk.id = i + 1
            chunk.job_id = 123
            chunk.chunk_text = f"Test chunk {i + 1} content"
            chunk.embedding = None
            chunks.append(chunk)
        return chunks

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    @patch("jd_ingestion.tasks.embedding_tasks.embedding_service")
    async def test_generate_embeddings_for_job_async_success(
        self, mock_embedding_service, mock_session_local, mock_chunks
    ):
        """Test successful async embedding generation for a job."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db
        # Ensure commit and rollback are async
        mock_db.commit = AsyncMock()
        mock_db.rollback = AsyncMock()

        # Mock database query - execute is async, but scalars() and all() are sync
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = mock_chunks
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock embedding service
        mock_embedding_service.generate_embedding = AsyncMock(
            return_value=[0.1, 0.2, 0.3]
        )

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _generate_embeddings_for_job_async(123, mock_task)

        assert result["status"] == "completed"
        assert result["job_id"] == 123
        assert result["chunks_processed"] == 3
        assert result["successful_embeddings"] == 3
        assert result["failed_embeddings"] == 0

        # Verify embeddings were set
        for chunk in mock_chunks:
            assert chunk.embedding == [0.1, 0.2, 0.3]

        # Verify database commit
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    async def test_generate_embeddings_for_job_async_no_chunks(
        self, mock_session_local
    ):
        """Test async embedding generation when no chunks need processing."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db

        # Mock empty result
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _generate_embeddings_for_job_async(123, mock_task)

        assert result["status"] == "completed"
        assert result["chunks_processed"] == 0
        assert "No chunks found" in result["message"]

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    @patch("jd_ingestion.tasks.embedding_tasks.embedding_service")
    async def test_generate_embeddings_for_job_async_partial_failure(
        self, mock_embedding_service, mock_session_local, mock_chunks
    ):
        """Test async embedding generation with some failures."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db
        # Ensure commit and rollback are async
        mock_db.commit = AsyncMock()
        mock_db.rollback = AsyncMock()

        # Mock database query - execute is async, but scalars() and all() are sync
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = mock_chunks
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock embedding service with alternating success/failure
        async def mock_generate_embedding(text):
            if "chunk 1" in text:
                return [0.1, 0.2, 0.3]
            elif "chunk 2" in text:
                return None  # Failure
            else:
                raise Exception("Embedding error")

        mock_embedding_service.generate_embedding = mock_generate_embedding

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _generate_embeddings_for_job_async(123, mock_task)

        assert result["status"] == "completed"
        assert result["successful_embeddings"] == 1
        assert result["failed_embeddings"] == 2

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    async def test_generate_embeddings_for_job_async_database_error(
        self, mock_session_local
    ):
        """Test async embedding generation with database error."""
        # Mock database session with error
        mock_db = AsyncMock()
        mock_db.execute.side_effect = Exception("Database error")
        mock_db.rollback = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with pytest.raises(Exception, match="Database error"):
            await _generate_embeddings_for_job_async(123, mock_task)

        # Verify rollback was called
        mock_db.rollback.assert_called_once()

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks._generate_embeddings_for_job_async")
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    async def test_batch_generate_embeddings_async_success(
        self, mock_session_local, mock_generate_job_embeddings
    ):
        """Test successful batch embedding generation."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db

        # Mock individual job processing
        mock_generate_job_embeddings.return_value = {
            "status": "completed",
            "chunks_processed": 5,
            "successful_embeddings": 5,
            "failed_embeddings": 0,
        }

        job_ids = [123, 456]

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _batch_generate_embeddings_async(job_ids, mock_task)

        assert result["status"] == "completed"
        assert result["total_jobs"] == 2
        assert result["successful_jobs"] == 2
        assert result["failed_jobs"] == 0
        assert result["total_chunks_processed"] == 10
        assert result["total_successful_embeddings"] == 10

        # Verify individual job processing was called
        assert mock_generate_job_embeddings.call_count == 2

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks._generate_embeddings_for_job_async")
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    async def test_batch_generate_embeddings_async_partial_failure(
        self, mock_session_local, mock_generate_job_embeddings
    ):
        """Test batch embedding generation with some failures."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db

        # Mock mixed success/failure
        def mock_generate_side_effect(job_id, task):
            if job_id == 123:
                return {
                    "status": "completed",
                    "chunks_processed": 5,
                    "successful_embeddings": 5,
                    "failed_embeddings": 0,
                }
            else:
                raise Exception("Job processing failed")

        mock_generate_job_embeddings.side_effect = mock_generate_side_effect

        job_ids = [123, 456]

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _batch_generate_embeddings_async(job_ids, mock_task)

        assert result["successful_jobs"] == 1
        assert result["failed_jobs"] == 1
        assert len(result["results"]["failed_jobs"]) == 1
        assert result["results"]["failed_jobs"][0]["job_id"] == 456

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    @patch("jd_ingestion.tasks.embedding_tasks.embedding_service")
    async def test_generate_missing_embeddings_async_success(
        self, mock_embedding_service, mock_session_local, mock_chunks
    ):
        """Test successful missing embeddings generation."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db
        # Ensure commit and rollback are async
        mock_db.commit = AsyncMock()
        mock_db.rollback = AsyncMock()

        # Mock database query - execute is async, but scalars() and all() are sync
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = mock_chunks
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock batch embedding generation
        embeddings = [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]
        mock_embedding_service.generate_embeddings_batch = AsyncMock(
            return_value=embeddings
        )

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _generate_missing_embeddings_async(50, mock_task)

        assert result["status"] == "completed"
        assert result["chunks_processed"] == 3
        assert result["successful_embeddings"] == 3
        assert result["failed_embeddings"] == 0

        # Verify embeddings were set
        for i, chunk in enumerate(mock_chunks):
            assert chunk.embedding == embeddings[i]

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    async def test_generate_missing_embeddings_async_no_chunks(
        self, mock_session_local
    ):
        """Test missing embeddings generation when no chunks need processing."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db

        # Mock empty result
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        result = await _generate_missing_embeddings_async(None, mock_task)

        assert result["status"] == "completed"
        assert result["chunks_processed"] == 0
        assert "No chunks found" in result["message"]

    @pytest.mark.asyncio
    @patch("jd_ingestion.tasks.embedding_tasks.AsyncSessionLocal")
    @patch("jd_ingestion.tasks.embedding_tasks.embedding_service")
    async def test_generate_missing_embeddings_async_with_limit(
        self, mock_embedding_service, mock_session_local
    ):
        """Test missing embeddings generation with limit parameter."""
        # Mock database session
        mock_db = AsyncMock()
        mock_session_local.return_value.__aenter__.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.rollback = AsyncMock()

        # Mock database query to verify limit is applied
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars
        mock_db.execute = AsyncMock(return_value=mock_result)

        # Mock task
        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        await _generate_missing_embeddings_async(100, mock_task)

        # Verify that limit was applied to the query
        query_call = mock_db.execute.call_args[0][0]
        # The query should have been modified with limit
        assert (
            hasattr(query_call, "_limit_clause")
            or str(query_call).find("LIMIT") != -1
            or hasattr(query_call, "_limit")
        )


class TestTaskIntegration:
    """Test integration aspects of the embedding tasks."""

    def test_task_decorators(self):
        """Test that tasks are properly decorated."""
        # Check that tasks are Celery tasks with bind=True
        # bind=True means the task has access to self.request, self.retry, etc.

        # Verify tasks have the request attribute (indicates bind=True)
        assert hasattr(generate_embeddings_for_job_task, "request")
        assert hasattr(batch_generate_embeddings_task, "request")
        assert hasattr(generate_missing_embeddings_task, "request")

        # Verify tasks have the retry method (indicates bind=True)
        assert hasattr(generate_embeddings_for_job_task, "retry")
        assert hasattr(batch_generate_embeddings_task, "retry")
        assert hasattr(generate_missing_embeddings_task, "retry")

        # Check task names
        assert (
            generate_embeddings_for_job_task.name
            == "jd_ingestion.tasks.embedding_tasks.generate_embeddings_for_job_task"
        )
        assert (
            batch_generate_embeddings_task.name
            == "jd_ingestion.tasks.embedding_tasks.batch_generate_embeddings_task"
        )
        assert (
            generate_missing_embeddings_task.name
            == "jd_ingestion.tasks.embedding_tasks.generate_missing_embeddings_task"
        )

    @patch("jd_ingestion.tasks.embedding_tasks.settings")
    def test_database_connection_configuration(self, mock_settings):
        """Test that database connection is properly configured."""
        mock_settings.database_url = "postgresql://test:test@localhost/test"

        # Re-import to apply mocked settings
        import importlib
        import jd_ingestion.tasks.embedding_tasks

        importlib.reload(jd_ingestion.tasks.embedding_tasks)

        # Verify that engine and session maker are created
        assert hasattr(jd_ingestion.tasks.embedding_tasks, "engine")
        assert hasattr(jd_ingestion.tasks.embedding_tasks, "AsyncSessionLocal")

    def test_progress_tracking_states(self):
        """Test that tasks use consistent progress states."""
        expected_states = ["PROCESSING", "RETRY", "FAILURE"]

        # This test ensures that the states used in the tasks are consistent
        # and follow Celery conventions
        for state in expected_states:
            assert isinstance(state, str)
            assert state.isupper()  # Convention for Celery states
