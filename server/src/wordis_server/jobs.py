"""Ingestion job manager — tracks async ingestion jobs with progress.

Jobs are created when a large file ingestion starts. The job tracks:
- job_id: unique identifier
- status: pending | running | completed | failed | cancelled
- progress: 0-100 percentage
- chunks_processed, nodes_extracted, edges_extracted
- phase: parsing | extracting | persisting | done
- error: error message if failed
- result: final result dict when completed

The manager uses asyncio queues for SSE streaming — each job has a
progress queue that the SSE endpoint reads from.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class JobStatus(StrEnum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


@dataclass
class IngestionJob:
    job_id: str
    project_id: str
    filename: str
    status: JobStatus = JobStatus.pending
    progress_pct: float = 0.0
    phase: str = "pending"
    chunks_processed: int = 0
    nodes_extracted: int = 0
    edges_extracted: int = 0
    bytes_processed: int = 0
    file_size: int = 0
    error: str | None = None
    result: dict[str, Any] | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    _progress_queue: asyncio.Queue | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "project_id": self.project_id,
            "filename": self.filename,
            "status": self.status.value,
            "progress_pct": self.progress_pct,
            "phase": self.phase,
            "chunks_processed": self.chunks_processed,
            "nodes_extracted": self.nodes_extracted,
            "edges_extracted": self.edges_extracted,
            "bytes_processed": self.bytes_processed,
            "file_size": self.file_size,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def update(self, **kwargs: Any) -> None:
        """Update job fields and push progress to the SSE queue."""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        self.updated_at = datetime.now(UTC).isoformat()
        if self._progress_queue:
            try:
                self._progress_queue.put_nowait(self.to_dict())
            except asyncio.QueueFull:
                pass  # Drop progress update if queue is full

    def get_progress_queue(self) -> asyncio.Queue:
        if self._progress_queue is None:
            self._progress_queue = asyncio.Queue(maxsize=64)
        return self._progress_queue


class JobManager:
    """Manages ingestion jobs — create, track, query, cancel."""

    def __init__(self) -> None:
        self._jobs: dict[str, IngestionJob] = {}
        self._cancelled: set[str] = set()

    def create_job(self, project_id: str, filename: str, file_size: int = 0) -> IngestionJob:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        job = IngestionJob(
            job_id=job_id,
            project_id=project_id,
            filename=filename,
            file_size=file_size,
        )
        self._jobs[job_id] = job
        return job

    def get_job(self, job_id: str) -> IngestionJob | None:
        return self._jobs.get(job_id)

    def list_jobs(self, project_id: str | None = None) -> list[IngestionJob]:
        if project_id:
            return [j for j in self._jobs.values() if j.project_id == project_id]
        return list(self._jobs.values())

    def cancel_job(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        if job.status in (JobStatus.completed, JobStatus.failed, JobStatus.cancelled):
            return False
        self._cancelled.add(job_id)
        job.update(status=JobStatus.cancelled, phase="cancelled")
        return True

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancelled

    def make_progress_callback(self, job_id: str):
        """Create a progress callback for the streaming pipeline."""
        def callback(progress: dict[str, Any]) -> None:
            job = self._jobs.get(job_id)
            if not job:
                return
            if self.is_cancelled(job_id):
                raise InterruptedError("Job cancelled by user")
            job.update(
                status=JobStatus.running,
                phase=progress.get("phase", "extracting"),
                progress_pct=progress.get("progress_pct", 0.0),
                chunks_processed=progress.get("chunks_processed", 0),
                nodes_extracted=progress.get("nodes_extracted", 0),
                edges_extracted=progress.get("edges_extracted", 0),
                bytes_processed=progress.get("bytes_processed", 0),
            )
        return callback


# Global job manager instance
job_manager = JobManager()
