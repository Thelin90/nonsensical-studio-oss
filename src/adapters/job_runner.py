"""Asynchronous request-reply for the lake explorer (docs/data-lake.md, "Jobs"): submit work, get a job id back at
once (202 Accepted), the work runs on a small thread pool, and status is read by polling GET /api/jobs/{id} or pushed
to subscribers as server-sent events (publish/subscribe per job). In memory: jobs are lost on restart, and the log
of finished jobs goes to ~/.cache/nonsensical-lake/jobs.jsonl."""

import json
import queue
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

Job = dict[str, Any]
LOG = Path.home() / ".cache" / "nonsensical-lake" / "jobs.jsonl"
DONE = ("done", "failed")


class Jobs:
    def __init__(self, workers: int = 2) -> None:
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lake-job")
        self.jobs: dict[str, Job] = {}
        self.subscribers: dict[str, list[queue.Queue[Job]]] = {}
        self.lock = threading.Lock()

    def _publish(self, job: Job) -> None:
        snapshot = {k: v for k, v in job.items() if k != "result"} | {"has_result": job.get("result") is not None}
        for q in self.subscribers.get(job["id"], []):
            q.put(snapshot)

    def _set(self, job: Job, **changes: Any) -> None:
        with self.lock:
            job.update(changes)
        self._publish(job)

    def submit(self, kind: str, params: dict[str, Any], work: Callable[[Callable[[str], None]], Any]) -> Job:
        """work(progress) runs in the background; progress(line) publishes a progress line to subscribers."""
        job: Job = {
            "id": uuid.uuid4().hex[:12],
            "kind": kind,
            "params": params,
            "status": "queued",
            "submitted": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "progress": [],
            "result": None,
            "error": None,
        }
        with self.lock:
            self.jobs[job["id"]] = job

        def progress(line: str) -> None:
            self._set(job, progress=(job["progress"] + [line])[-50:])

        def run() -> None:
            self._set(job, status="running", started=time.strftime("%Y-%m-%dT%H:%M:%S"))
            try:
                result = work(progress)
                self._set(job, status="done", result=result)
            except Exception as e:  # a failed job reports why, it never takes the server down
                self._set(job, status="failed", error=f"{type(e).__name__}: {e}")
            self._set(job, finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
            LOG.parent.mkdir(parents=True, exist_ok=True)
            with LOG.open("a") as f:
                f.write(
                    json.dumps({k: job[k] for k in ("id", "kind", "status", "submitted", "finished", "error")}) + "\n"
                )

        self.pool.submit(run)
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def recent(self, n: int = 30) -> list[Job]:
        return [{k: v for k, v in j.items() if k != "result"} for j in list(self.jobs.values())[-n:]][::-1]

    def subscribe(self, job_id: str) -> "queue.Queue[Job]":
        q: queue.Queue[Job] = queue.Queue()
        with self.lock:
            self.subscribers.setdefault(job_id, []).append(q)
        job = self.jobs[job_id]
        q.put({k: v for k, v in job.items() if k != "result"} | {"has_result": job.get("result") is not None})
        return q

    def unsubscribe(self, job_id: str, q: "queue.Queue[Job]") -> None:
        with self.lock:
            if q in self.subscribers.get(job_id, []):
                self.subscribers[job_id].remove(q)
