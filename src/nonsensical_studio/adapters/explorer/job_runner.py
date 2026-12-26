"""Asynchronous request-reply for the lake explorer (docs/data-lake.md, "Jobs"): submit returns a job id at once, the
work runs on a small thread pool, and status is polled or pushed to subscribers as server-sent events. Jobs live in
memory; finished ones are logged to ~/.cache/nonsensical-lake/jobs.jsonl."""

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
LOGGED = ("id", "kind", "status", "submitted", "finished", "error")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _snapshot(job: Job) -> Job:
    return {k: v for k, v in job.items() if k != "result"} | {"has_result": job.get("result") is not None}


class Jobs:
    def __init__(self, workers: int = 2) -> None:
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lake-job")
        self.jobs: dict[str, Job] = {}
        self.subscribers: dict[str, list[queue.Queue[Job]]] = {}
        self.lock = threading.Lock()

    def _set(self, job: Job, **changes: Any) -> None:
        with self.lock:
            job.update(changes)
        for q in self.subscribers.get(job["id"], []):
            q.put(_snapshot(job))

    def submit(self, kind: str, params: dict[str, Any], work: Callable[[Callable[[str], None]], Any]) -> Job:
        """work(progress) runs in the background; progress(line) publishes a progress line to subscribers."""
        job: Job = {"id": uuid.uuid4().hex[:12], "kind": kind, "params": params, "status": "queued",
                    "submitted": _now(), "progress": [], "result": None, "error": None}  # fmt: skip
        with self.lock:
            self.jobs[job["id"]] = job

        def progress(line: str) -> None:
            self._set(job, progress=(job["progress"] + [line])[-50:])

        def run() -> None:
            self._set(job, status="running", started=_now())
            try:
                self._set(job, status="done", result=work(progress))
            except Exception as e:  # a failed job reports why, it never takes the server down
                self._set(job, status="failed", error=f"{type(e).__name__}: {e}")
            self._set(job, finished=_now())
            LOG.parent.mkdir(parents=True, exist_ok=True)
            with LOG.open("a") as f:
                f.write(json.dumps({k: job[k] for k in LOGGED}) + "\n")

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
        q.put(_snapshot(self.jobs[job_id]))
        return q

    def unsubscribe(self, job_id: str, q: "queue.Queue[Job]") -> None:
        with self.lock:
            if q in self.subscribers.get(job_id, []):
                self.subscribers[job_id].remove(q)
