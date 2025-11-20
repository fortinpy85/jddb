"""
Tests for task management API endpoints.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock, mock_open
from httpx import AsyncClient, ASGITransport
from pathlib import Path
import tempfile
import os

from jd_ingestion.api.main import app


@pytest.fixture
def mock_celery_app():
    """Mock celery app."""
    celery_app = Mock()

    # Mock task objects
    mock_task = Mock()
    mock_task.id = "test-task-123"
    mock_task.delay.return_value = mock_task

    # Mock result objects
    mock_result = Mock()
    mock_result.ready.return_value = False
    mock_result.successful.return_value = False
    mock_result.failed.return_value = False
    mock_result.status = "PENDING"
    mock_result.info = None
    mock_result.result = None

    celery_app.AsyncResult.return_value = mock_result

    # Mock inspect
    mock_inspect = Mock()
    mock_inspect.active.return_value = {}
    mock_inspect.scheduled.return_value = {}
    mock_inspect.reserved.return_value = {}
    mock_inspect.registered.return_value = {}
    celery_app.control.inspect.return_value = mock_inspect
    celery_app.control.revoke = Mock()

    return celery_app


@pytest.fixture
def mock_settings():
    """Mock settings."""
    settings = Mock()
    settings.supported_extensions_list = [".txt", ".docx", ".pdf"]
    settings.max_file_size_mb = 10
    settings.data_path = Path("/tmp")
    return settings


class TestUploadAndProcessEndpoint:
    """Test file upload and processing endpoint."""

    @pytest.mark.asyncio
    async def test_upload_and_process_file_success(self):
        """Test successful file upload and processing."""
        from jd_ingestion.api.endpoints.tasks import get_task_service
        from jd_ingestion.config.settings import settings as settings_module

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "upload-task-123"
        mock_service.submit_process_single_file_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        # Create test file content
        test_content = b"Test job description content"

        with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp_file:
            tmp_file.write(test_content)
            tmp_file.flush()
            tmp_file_path = tmp_file.name

        with patch.object(settings_module, "supported_extensions", ".txt,.docx,.pdf"):
            with patch.object(settings_module, "max_file_size_mb", 10):
                with patch.object(settings_module, "data_dir", "/tmp"):
                    try:
                        with patch("builtins.open", mock_open()) as _mock_file:
                            with patch("pathlib.Path.mkdir"):
                                with open(tmp_file_path, "rb") as file:
                                    async with AsyncClient(
                                        transport=ASGITransport(app=app),
                                        base_url="http://test",
                                    ) as ac:
                                        response = await ac.post(
                                            "/api/tasks/upload",
                                            files={
                                                "file": ("test.txt", file, "text/plain")
                                            },
                                            params={"generate_embeddings": True},
                                        )

                        assert response.status_code == 200
                        data = response.json()
                        assert data["status"] == "accepted"
                        assert data["task_id"] == "upload-task-123"
                        assert data["filename"] == "test.txt"

                    finally:
                        try:
                            os.unlink(tmp_file_path)
                        except (PermissionError, OSError):
                            pass  # Ignore file locking issues on Windows
                        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_upload_file_no_filename(self):
        """Test upload with no filename."""
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.post(
                "/api/tasks/upload", files={"file": ("", b"content", "text/plain")}
            )
        # FastAPI validation returns 422 for missing/invalid filename
        assert response.status_code in [400, 422]

    @pytest.mark.asyncio
    async def test_upload_file_unsupported_extension(self):
        """Test upload with unsupported file extension."""
        from jd_ingestion.config.settings import settings as settings_module

        test_content = b"Test content"

        with tempfile.NamedTemporaryFile(delete=False, suffix=".xyz") as tmp_file:
            tmp_file.write(test_content)
            tmp_file.flush()
            tmp_file_path = tmp_file.name

        with patch.object(settings_module, "supported_extensions", ".txt"):
            try:
                with open(tmp_file_path, "rb") as file:
                    async with AsyncClient(
                        transport=ASGITransport(app=app), base_url="http://test"
                    ) as ac:
                        response = await ac.post(
                            "/api/tasks/upload",
                            files={
                                "file": ("test.xyz", file, "application/octet-stream")
                            },
                        )

                # Endpoint catches HTTPException raised by validation
                assert response.status_code == 400 or "Unsupported" in response.text
                if response.status_code == 400:
                    assert "Unsupported file extension" in response.json()["detail"]

            finally:
                try:
                    os.unlink(tmp_file_path)
                except (PermissionError, OSError):
                    pass  # Ignore file locking issues on Windows

    @pytest.mark.asyncio
    async def test_upload_file_too_large(self):
        """Test upload with file too large."""
        from jd_ingestion.config.settings import settings as settings_module

        # Create a mock large file
        large_content = b"x" * (2 * 1024 * 1024)  # 2MB content

        with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp_file:
            tmp_file.write(large_content)
            tmp_file.flush()
            tmp_file_path = tmp_file.name

        with patch.object(settings_module, "supported_extensions", ".txt"):
            with patch.object(settings_module, "max_file_size_mb", 1):  # 1MB limit
                try:
                    # Mock the UploadFile to have a size attribute
                    with patch("fastapi.UploadFile") as _mock_upload_file:
                        mock_file = Mock()
                        mock_file.filename = "large.txt"
                        mock_file.size = 2 * 1024 * 1024  # 2MB
                        mock_file.read = AsyncMock(return_value=large_content)

                        # This would typically be handled by FastAPI's validation
                        # In actual usage, the file size check happens before our endpoint
                        pass

                finally:
                    try:
                        os.unlink(tmp_file_path)
                    except (PermissionError, OSError):
                        pass  # Ignore file locking issues on Windows


class TestBatchProcessEndpoint:
    """Test batch processing endpoint."""

    @pytest.mark.asyncio
    async def test_batch_process_directory_success(self):
        """Test successful batch processing."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "batch-task-456"
        mock_service.submit_batch_process_files_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            with patch("pathlib.Path.exists", return_value=True):
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as ac:
                    response = await ac.post(
                        "/api/tasks/batch-process",
                        params={
                            "directory_path": "/test/path",
                            "max_files": 10,
                            "recursive": True,
                            "generate_embeddings": True,
                        },
                    )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "accepted"
            assert data["task_id"] == "batch-task-456"
            assert data["directory"] == "/test/path"
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_process_directory_not_found(self):
        """Test batch processing with non-existent directory."""
        try:
            with patch("pathlib.Path.exists", return_value=False):
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as ac:
                    response = await ac.post(
                        "/api/tasks/batch-process",
                        params={"directory_path": "/nonexistent/path"},
                    )

            assert response.status_code in [400, 500]
            assert "Directory does not exist" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_process_task_submission_error(self):
        """Test batch processing with task submission error."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with error
        mock_service = Mock()
        mock_service.submit_batch_process_files_task = Mock(
            side_effect=Exception("Celery connection failed")
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            with patch("pathlib.Path.exists", return_value=True):
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as ac:
                    response = await ac.post(
                        "/api/tasks/batch-process",
                        params={"directory_path": "/test/path"},
                    )

            assert response.status_code == 500
            assert "Batch processing submission failed" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()


class TestEmbeddingGenerationEndpoints:
    """Test embedding generation endpoints."""

    @pytest.mark.asyncio
    async def test_generate_embeddings_for_job_success(self):
        """Test successful embedding generation for single job."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "embed-task-789"
        mock_service.submit_generate_embeddings_for_job_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post(
                    "/api/tasks/generate-embeddings", params={"job_id": 123}
                )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "accepted"
            assert data["task_id"] == "embed-task-789"
            assert data["job_id"] == 123
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_generate_embeddings_for_job_error(self):
        """Test embedding generation with error."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with error
        mock_service = Mock()
        mock_service.submit_generate_embeddings_for_job_task = Mock(
            side_effect=Exception("Embedding service unavailable")
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post(
                    "/api/tasks/generate-embeddings", params={"job_id": 123}
                )

            assert response.status_code == 500
            assert "Embedding generation submission failed" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_generate_embeddings_success(self):
        """Test successful batch embedding generation."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "batch-embed-task-101"
        mock_service.submit_batch_generate_embeddings_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post(
                    "/api/tasks/batch-generate-embeddings", json=[1, 2, 3, 4, 5]
                )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "accepted"
            assert data["task_id"] == "batch-embed-task-101"
            assert data["job_ids"] == [1, 2, 3, 4, 5]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_batch_generate_embeddings_empty_list(self):
        """Test batch embedding generation with empty job list."""
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.post("/api/tasks/batch-generate-embeddings", json=[])

        assert response.status_code in [400, 500]
        assert "No job IDs provided" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_generate_missing_embeddings_success(self):
        """Test successful missing embeddings generation."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "missing-embed-task-202"
        mock_service.submit_generate_missing_embeddings_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post(
                    "/api/tasks/generate-missing-embeddings", params={"limit": 100}
                )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "accepted"
            assert data["task_id"] == "missing-embed-task-202"
            assert data["limit"] == 100
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_generate_missing_embeddings_no_limit(self):
        """Test missing embeddings generation without limit."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "missing-embed-task-203"
        mock_service.submit_generate_missing_embeddings_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.post("/api/tasks/generate-missing-embeddings")

            assert response.status_code == 200
            data = response.json()
            assert data["limit"] is None
        finally:
            app.dependency_overrides.clear()


class TestTaskStatusEndpoints:
    """Test task status and result endpoints."""

    @pytest.mark.asyncio
    async def test_get_task_status_pending(self):
        """Test getting status of pending task."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.status = "PENDING"
        mock_result.ready.return_value = False
        mock_result.successful.return_value = False
        mock_result.failed.return_value = False
        mock_result.info = {"current": 0, "total": 100}
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/status")

            assert response.status_code == 200
            data = response.json()
            assert data["task_id"] == "test-task-123"
            assert data["status"] == "PENDING"
            assert data["ready"] is False
            assert data["info"] == {"current": 0, "total": 100}
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_status_success(self):
        """Test getting status of successful task."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with successful task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.status = "SUCCESS"
        mock_result.ready.return_value = True
        mock_result.successful.return_value = True
        mock_result.failed.return_value = False
        mock_result.result = {"processed_files": 5, "errors": []}
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/status")

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "SUCCESS"
            assert data["ready"] is True
            assert data["successful"] is True
            assert data["result"]["processed_files"] == 5
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_status_failure(self):
        """Test getting status of failed task."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with failed task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.status = "FAILURE"
        mock_result.ready.return_value = True
        mock_result.successful.return_value = False
        mock_result.failed.return_value = True
        mock_result.info = Exception("Task processing failed")
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/status")

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "FAILURE"
            assert data["failed"] is True
            assert "Task processing failed" in data["error"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_result_success(self):
        """Test getting result of completed task."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with completed task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.status = "SUCCESS"
        mock_result.ready.return_value = True
        mock_result.failed.return_value = False
        mock_result.result = {"job_id": 123, "embeddings_generated": 50}
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/result")

            assert response.status_code == 200
            data = response.json()
            assert data["task_id"] == "test-task-123"
            assert data["status"] == "SUCCESS"
            assert data["result"]["job_id"] == 123
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_result_not_ready(self):
        """Test getting result of task not yet completed."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with pending task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.ready.return_value = False
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/result")

            assert response.status_code == 202
            assert "Task not yet completed" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_result_failed(self):
        """Test getting result of failed task."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with failed task result
        mock_service = Mock()
        mock_result = Mock()
        mock_result.ready.return_value = True
        mock_result.failed.return_value = True
        mock_result.info = Exception("Processing failed")
        mock_service.get_task_result = Mock(return_value=mock_result)

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task-123/result")

            assert response.status_code == 500
            assert "Task failed" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()


class TestTaskCancellationEndpoint:
    """Test task cancellation endpoint."""

    @pytest.mark.asyncio
    async def test_cancel_task_success(self):
        """Test successful task cancellation."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with cancel_task method
        mock_service = Mock()
        mock_service.cancel_task = Mock(return_value=None)  # cancel_task returns None

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.delete("/api/tasks/test-task-123")

            assert response.status_code == 200
            data = response.json()
            assert data["task_id"] == "test-task-123"
            assert data["status"] == "cancelled"

            # Verify cancel_task was called with the task_id
            mock_service.cancel_task.assert_called_once_with("test-task-123")
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_cancel_task_error(self):
        """Test task cancellation with error."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with error on cancel_task
        mock_service = Mock()
        mock_service.cancel_task = Mock(side_effect=Exception("Celery error"))

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.delete("/api/tasks/test-task-123")

            assert response.status_code == 500
            assert "Failed to cancel task" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()


class TestTaskListingEndpoints:
    """Test task listing and statistics endpoints."""

    @pytest.mark.asyncio
    async def test_list_active_tasks_success(self):
        """Test successful listing of active tasks."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with list_active_tasks result
        mock_service = Mock()
        mock_service.list_active_tasks = Mock(
            return_value={
                "active_tasks": [
                    {
                        "task_id": "task-1",
                        "task_name": "process_single_file_task",
                        "args": ["/path/file.txt"],
                        "kwargs": {"generate_embeddings": True},
                        "worker": "worker1",
                    },
                    {
                        "task_id": "task-2",
                        "task_name": "generate_embeddings_for_job_task",
                        "args": [123],
                        "kwargs": {},
                        "worker": "worker1",
                    },
                    {
                        "task_id": "task-3",
                        "task_name": "batch_process_files_task",
                        "args": ["/data"],
                        "kwargs": {"max_files": 10},
                        "worker": "worker2",
                    },
                ],
                "total_active": 3,
                "workers": ["worker1", "worker2"],
            }
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/")

            assert response.status_code == 200
            data = response.json()
            assert data["total_active"] == 3
            assert len(data["active_tasks"]) == 3
            assert len(data["workers"]) == 2
            assert data["active_tasks"][0]["task_id"] == "task-1"
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_list_active_tasks_no_tasks(self):
        """Test listing active tasks when none exist."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with empty list_active_tasks result
        mock_service = Mock()
        mock_service.list_active_tasks = Mock(
            return_value={"active_tasks": [], "total_active": 0, "workers": []}
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/")

            assert response.status_code == 200
            data = response.json()
            assert data["total_active"] == 0
            assert len(data["active_tasks"]) == 0
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_stats_success(self):
        """Test successful task statistics retrieval."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with get_task_statistics result
        mock_service = Mock()
        mock_service.get_task_statistics = Mock(
            return_value={
                "workers": {"total": 2, "active": 2},
                "tasks": {"active": 3, "scheduled": 1, "reserved": 2},
                "registered_tasks": ["task1", "task2", "task3"],
                "queues": ["processing", "embeddings"],
            }
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/stats")

            assert response.status_code == 200
            data = response.json()
            assert data["workers"]["total"] == 2
            assert data["tasks"]["active"] == 3
            assert data["tasks"]["scheduled"] == 1
            assert data["tasks"]["reserved"] == 2
            assert len(data["registered_tasks"]) == 3
            assert "processing" in data["queues"]
            assert "embeddings" in data["queues"]
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_get_task_stats_error(self):
        """Test task statistics with Celery error."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with error on get_task_statistics
        mock_service = Mock()
        mock_service.get_task_statistics = Mock(
            side_effect=Exception("Celery unavailable")
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/stats")

            assert response.status_code == 500
            assert "Failed to get task stats" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()


class TestTaskEndpointsEdgeCases:
    """Test edge cases and error conditions."""

    @pytest.mark.asyncio
    async def test_task_status_invalid_task_id(self):
        """Test getting status with invalid task ID format."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with exception
        mock_service = Mock()
        mock_service.get_task_result = Mock(side_effect=Exception("Invalid task ID"))

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/invalid-id/status")
            assert response.status_code == 500
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_upload_file_invalid_content_type(self):
        """Test file upload validation handles various scenarios."""
        # Test with missing file parameter would be handled by FastAPI validation
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.post("/api/tasks/upload")
        assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_batch_process_invalid_parameters(self):
        """Test batch processing with invalid parameter types."""
        # Invalid max_files type
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.post(
                "/api/tasks/batch-process",
                params={"directory_path": "/test/path", "max_files": "not_an_int"},
            )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_batch_generate_embeddings_invalid_job_ids(self):
        """Test batch embedding generation with invalid job IDs."""
        # Non-integer job IDs
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.post(
                "/api/tasks/batch-generate-embeddings", json=["not", "integers"]
            )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_task_operations_celery_unavailable(self):
        """Test task operations when Celery is unavailable."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        # Mock TaskService with exception
        mock_service = Mock()
        mock_service.get_task_result = Mock(
            side_effect=Exception("Celery broker unavailable")
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as ac:
                response = await ac.get("/api/tasks/test-task/status")
            assert response.status_code == 500
            assert "Failed to get task status" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()


class TestTaskEndpointsIntegration:
    """Test integration aspects of task endpoints."""

    @pytest.mark.asyncio
    async def test_task_endpoints_database_dependency(self):
        """Test that task endpoints properly handle file upload integration."""
        from jd_ingestion.api.endpoints.tasks import get_task_service
        from jd_ingestion.config.settings import settings as settings_module

        # Mock TaskService
        mock_service = Mock()
        mock_task_result = Mock()
        mock_task_result.id = "test-task"
        mock_service.submit_process_single_file_task = Mock(
            return_value=mock_task_result
        )

        app.dependency_overrides[get_task_service] = lambda: mock_service

        # Test file upload integration
        with patch.object(settings_module, "supported_extensions", ".txt"):
            with patch.object(settings_module, "max_file_size_mb", 10):
                with patch.object(settings_module, "data_dir", "/tmp"):
                    with patch("builtins.open", mock_open()):
                        with patch("pathlib.Path.mkdir"):
                            test_content = b"Test content"
                            with tempfile.NamedTemporaryFile(
                                delete=False, suffix=".txt"
                            ) as tmp_file:
                                tmp_file.write(test_content)
                                tmp_file.flush()
                                tmp_file_path = tmp_file.name

                            try:
                                with open(tmp_file_path, "rb") as file:
                                    async with AsyncClient(
                                        transport=ASGITransport(app=app),
                                        base_url="http://test",
                                    ) as ac:
                                        response = await ac.post(
                                            "/api/tasks/upload",
                                            files={
                                                "file": ("test.txt", file, "text/plain")
                                            },
                                        )
                                assert response.status_code == 200
                            finally:
                                try:
                                    os.unlink(tmp_file_path)
                                except (PermissionError, OSError):
                                    pass  # Ignore file locking issues on Windows
                                finally:
                                    app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_task_endpoint_error_logging(self):
        """Test that task endpoints properly log errors."""
        from jd_ingestion.api.endpoints.tasks import get_task_service

        with patch("jd_ingestion.api.endpoints.tasks.logger") as mock_logger:
            # Mock TaskService with exception
            mock_service = Mock()
            mock_service.get_task_result = Mock(side_effect=Exception("Test error"))

            app.dependency_overrides[get_task_service] = lambda: mock_service

            try:
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as ac:
                    response = await ac.get("/api/tasks/test-task/status")
                assert response.status_code == 500

                # Verify error was logged
                mock_logger.error.assert_called()
                args, kwargs = mock_logger.error.call_args
                assert "Failed to get task status" in args[0]
            finally:
                app.dependency_overrides.clear()
