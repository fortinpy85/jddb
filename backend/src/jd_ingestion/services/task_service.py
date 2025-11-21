# backend/src/jd_ingestion/services/task_service.py

from typing import Any, Dict, List, Optional
from celery.result import AsyncResult

from ..tasks.processing_tasks import process_single_file_task, batch_process_files_task
from ..tasks.embedding_tasks import (
    generate_embeddings_for_job_task,
    batch_generate_embeddings_task,
    generate_missing_embeddings_task,
)
from ..tasks.celery_app import celery_app


class TaskService:
    def __init__(self):
        pass

    def submit_process_single_file_task(
        self, file_path: str, generate_embeddings: bool
    ) -> AsyncResult:
        return process_single_file_task.delay(file_path, generate_embeddings)

    def submit_batch_process_files_task(
        self,
        directory_path: str,
        max_files: Optional[int],
        recursive: bool,
        generate_embeddings: bool,
    ) -> AsyncResult:
        return batch_process_files_task.delay(
            directory_path, max_files, recursive, generate_embeddings
        )

    def submit_generate_embeddings_for_job_task(self, job_id: int) -> AsyncResult:
        return generate_embeddings_for_job_task.delay(job_id)

    def submit_batch_generate_embeddings_task(self, job_ids: List[int]) -> AsyncResult:
        return batch_generate_embeddings_task.delay(job_ids)

    def submit_generate_missing_embeddings_task(
        self, limit: Optional[int]
    ) -> AsyncResult:
        return generate_missing_embeddings_task.delay(limit)

    def get_task_result(self, task_id: str) -> AsyncResult:
        return celery_app.AsyncResult(task_id)

    def cancel_task(self, task_id: str) -> None:
        celery_app.control.revoke(task_id, terminate=True)

    def list_active_tasks(self) -> Dict[str, Any]:
        inspect = celery_app.control.inspect()
        active_tasks = inspect.active() or {}

        all_tasks = []
        for worker, tasks in active_tasks.items():
            for task in tasks:
                all_tasks.append(
                    {
                        "task_id": task["id"],
                        "task_name": task["name"],
                        "worker": worker,
                        "args": task["args"],
                        "kwargs": task["kwargs"],
                    }
                )
        return {
            "active_tasks": all_tasks,
            "total_active": len(all_tasks),
            "workers": list(active_tasks.keys()),
        }

    def get_task_statistics(self) -> Dict[str, Any]:
        inspect = celery_app.control.inspect()

        active_tasks = inspect.active() or {}
        scheduled_tasks = inspect.scheduled() or {}
        reserved_tasks = inspect.reserved() or {}
        registered_tasks = inspect.registered() or {}

        total_active = sum(len(tasks) for tasks in active_tasks.values())
        total_scheduled = sum(len(tasks) for tasks in scheduled_tasks.values())
        total_reserved = sum(len(tasks) for tasks in reserved_tasks.values())

        workers = list(active_tasks.keys()) if active_tasks else []

        return {
            "workers": {"total": len(workers), "active_workers": workers},
            "tasks": {
                "active": total_active,
                "scheduled": total_scheduled,
                "reserved": total_reserved,
            },
            "registered_tasks": (
                list(registered_tasks.values())[0] if registered_tasks else []
            ),
            "queues": ["processing", "embeddings"],  # Our configured queues
        }
