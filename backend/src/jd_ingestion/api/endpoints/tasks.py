"""
Task management API endpoints for Celery-based background processing.
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List, Any, Dict
from pathlib import Path

from ...services.task_service import TaskService
from ...utils.logging import get_logger
from ...config.settings import settings


async def get_task_service() -> TaskService:
    return TaskService()


logger = get_logger(__name__)
router = APIRouter(tags=["tasks"])


class UploadAndProcessFileResponse(BaseModel):
    status: str
    task_id: str
    filename: str
    message: str


@router.post("/upload", response_model=UploadAndProcessFileResponse)
async def upload_and_process_file(
    file: UploadFile = File(...),
    generate_embeddings: bool = True,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Upload a file and process it using Celery.

    Args:
        file: The uploaded file
        generate_embeddings: Whether to generate embeddings after processing

    Returns:
        Task information for tracking progress
    """
    try:
        # Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")

        # Check file extension
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in settings.supported_extensions_list:
            raise HTTPException(
                status_code=400, detail=f"Unsupported file extension: {file_ext}"
            )

        # Check file size
        if (
            hasattr(file, "size")
            and file.size is not None
            and file.size > settings.max_file_size_mb * 1024 * 1024
        ):
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Maximum size: {settings.max_file_size_mb}MB",
            )

        # Save uploaded file temporarily
        upload_dir = settings.data_path / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        temp_file_path = upload_dir / file.filename

        with open(temp_file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Submit to Celery
        task = task_service.submit_process_single_file_task(
            str(temp_file_path), generate_embeddings
        )

        logger.info(
            "File upload task submitted",
            filename=file.filename,
            task_id=task.id,
            temp_path=str(temp_file_path),
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "filename": file.filename,
            "message": "File upload task submitted. Use /tasks/{task_id}/status to track progress.",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "File upload submission failed", filename=file.filename, error=str(e)
        )
        raise HTTPException(
            status_code=500, detail=f"Upload submission failed: {str(e)}"
        )


class BatchProcessDirectoryResponse(BaseModel):
    status: str
    task_id: str
    directory: str
    message: str


@router.post("/batch-process", response_model=BatchProcessDirectoryResponse)
async def batch_process_directory(
    directory_path: str,
    max_files: Optional[int] = None,
    recursive: bool = True,
    generate_embeddings: bool = True,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Start batch processing of files in a directory using Celery.

    Args:
        directory_path: Path to directory containing files
        max_files: Maximum number of files to process
        recursive: Whether to scan subdirectories
        generate_embeddings: Whether to generate embeddings after processing

    Returns:
        Task information for tracking progress
    """
    try:
        # Validate directory
        data_path = Path(directory_path)
        if not data_path.exists():
            raise HTTPException(status_code=400, detail="Directory does not exist")

        # Submit batch processing task to Celery
        task = task_service.submit_batch_process_files_task(
            directory_path, max_files, recursive, generate_embeddings
        )

        logger.info(
            "Batch processing task submitted",
            directory=directory_path,
            task_id=task.id,
            max_files=max_files,
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "directory": directory_path,
            "message": "Batch processing task submitted. Use /tasks/{task_id}/status to track progress.",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Batch processing submission failed", directory=directory_path, error=str(e)
        )
        raise HTTPException(
            status_code=500, detail=f"Batch processing submission failed: {str(e)}"
        )


class GenerateEmbeddingsForJobResponse(BaseModel):
    status: str
    task_id: str
    job_id: int
    message: str


@router.post("/generate-embeddings", response_model=GenerateEmbeddingsForJobResponse)
async def generate_embeddings_for_job(
    job_id: int,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Generate embeddings for a specific job using Celery.

    Args:
        job_id: ID of the job to generate embeddings for

    Returns:
        Task information for tracking progress
    """
    try:
        # Submit embedding generation task to Celery
        task = task_service.submit_generate_embeddings_for_job_task(job_id)

        logger.info(
            "Embedding generation task submitted", job_id=job_id, task_id=task.id
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "job_id": job_id,
            "message": "Embedding generation task submitted. Use /tasks/{task_id}/status to track progress.",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Embedding generation submission failed", job_id=job_id, error=str(e)
        )
        raise HTTPException(
            status_code=500, detail=f"Embedding generation submission failed: {str(e)}"
        )


class BatchGenerateEmbeddingsResponse(BaseModel):
    status: str
    task_id: str
    job_ids: List[int]
    message: str


@router.post(
    "/batch-generate-embeddings", response_model=BatchGenerateEmbeddingsResponse
)
async def batch_generate_embeddings(
    job_ids: List[int],
    task_service: TaskService = Depends(get_task_service),
):
    """
    Generate embeddings for multiple jobs using Celery.

    Args:
        job_ids: List of job IDs to generate embeddings for

    Returns:
        Task information for tracking progress
    """
    try:
        if not job_ids:
            raise HTTPException(status_code=400, detail="No job IDs provided")

        # Submit batch embedding generation task to Celery
        task = task_service.submit_batch_generate_embeddings_task(job_ids)

        logger.info(
            "Batch embedding generation task submitted",
            job_count=len(job_ids),
            task_id=task.id,
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "job_ids": job_ids,
            "message": "Batch embedding generation task submitted. Use /tasks/{task_id}/status to track progress.",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Batch embedding generation submission failed", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Batch embedding generation submission failed: {str(e)}",
        )


class GenerateMissingEmbeddingsResponse(BaseModel):
    status: str
    task_id: str
    limit: Optional[int]
    message: str


@router.post(
    "/generate-missing-embeddings", response_model=GenerateMissingEmbeddingsResponse
)
async def generate_missing_embeddings(
    limit: Optional[int] = None,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Generate embeddings for all chunks that don't have them using Celery.

    Args:
        limit: Maximum number of chunks to process

    Returns:
        Task information for tracking progress
    """
    try:
        # Submit missing embeddings generation task to Celery
        task = task_service.submit_generate_missing_embeddings_task(limit)

        logger.info(
            "Missing embeddings generation task submitted", limit=limit, task_id=task.id
        )

        return {
            "status": "accepted",
            "task_id": task.id,
            "limit": limit,
            "message": "Missing embeddings generation task submitted. Use /tasks/{task_id}/status to track progress.",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Missing embeddings generation submission failed", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Missing embeddings generation submission failed: {str(e)}",
        )


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    ready: bool
    successful: Optional[bool]
    failed: Optional[bool]
    result: Optional[Any] = None
    error: Optional[str] = None
    info: Optional[Dict[str, Any]] = None


@router.get("/{task_id}/status", response_model=TaskStatusResponse)
async def get_task_status(
    task_id: str,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Get the status of a Celery task.

    Args:
        task_id: The task ID to check

    Returns:
        Task status information
    """
    try:
        # Get task result from Celery
        result = task_service.get_task_result(task_id)

        response = {
            "task_id": task_id,
            "status": result.status,
            "ready": result.ready(),
            "successful": result.successful() if result.ready() else None,
            "failed": result.failed() if result.ready() else None,
        }

        # Add result if task is completed
        if result.ready():
            if result.successful():
                response["result"] = result.result
            elif result.failed():
                response["error"] = str(result.info)
        else:
            # Add progress info if available
            if result.info and isinstance(result.info, dict):
                response["info"] = result.info

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get task status", task_id=task_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to get task status: {str(e)}"
        )


class TaskResultResponse(BaseModel):
    task_id: str
    status: str
    result: Any


@router.get("/{task_id}/result", response_model=TaskResultResponse)
async def get_task_result(
    task_id: str,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Get the result of a completed Celery task.

    Args:
        task_id: The task ID to get result for

    Returns:
        Task result
    """
    try:
        # Get task result from Celery
        result = task_service.get_task_result(task_id)

        if not result.ready():
            raise HTTPException(status_code=202, detail="Task not yet completed")

        if result.failed():
            raise HTTPException(
                status_code=500, detail=f"Task failed: {str(result.info)}"
            )

        return {"task_id": task_id, "status": result.status, "result": result.result}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get task result", task_id=task_id, error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to get task result: {str(e)}"
        )


class CancelTaskResponse(BaseModel):
    task_id: str
    status: str
    message: str


@router.delete("/{task_id}", response_model=CancelTaskResponse)
async def cancel_task(
    task_id: str,
    task_service: TaskService = Depends(get_task_service),
):
    """
    Cancel a running Celery task.

    Args:
        task_id: The task ID to cancel

    Returns:
        Cancellation status
    """
    try:
        # Revoke task in Celery
        task_service.cancel_task(task_id)

        logger.info("Task cancelled", task_id=task_id)

        return {
            "task_id": task_id,
            "status": "cancelled",
            "message": "Task cancellation requested",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to cancel task", task_id=task_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to cancel task: {str(e)}")


class ActiveTaskItem(BaseModel):
    task_id: str
    task_name: str
    worker: str
    args: List[Any]
    kwargs: Dict[str, Any]


class ListActiveTasksResponse(BaseModel):
    active_tasks: List[ActiveTaskItem]
    total_active: int
    workers: List[str]


@router.get("/", response_model=ListActiveTasksResponse)
async def list_active_tasks(
    task_service: TaskService = Depends(get_task_service),
):
    """
    List all active tasks in Celery.

    Returns:
        List of active tasks
    """
    try:
        result = task_service.list_active_tasks()

        if not result["active_tasks"]:
            return {"active_tasks": [], "total_active": 0, "workers": []}

        return {
            "active_tasks": result["active_tasks"],
            "total_active": result["total_active"],
            "workers": result["workers"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to list active tasks", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to list active tasks: {str(e)}"
        )


class TaskStatsResponse(BaseModel):
    workers: Dict[str, Any]
    tasks: Dict[str, int]
    registered_tasks: List[str]
    queues: List[str]


@router.get("/stats", response_model=TaskStatsResponse)
async def get_task_stats(
    task_service: TaskService = Depends(get_task_service),
):
    """
    Get Celery task statistics.

    Returns:
        Task statistics
    """
    try:
        return task_service.get_task_statistics()

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get task stats", error=str(e))
        raise HTTPException(
            status_code=500, detail=f"Failed to get task stats: {str(e)}"
        )
