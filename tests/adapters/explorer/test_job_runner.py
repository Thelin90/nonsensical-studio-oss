import time

from nonsensical_studio.adapters.explorer.job_runner import Jobs


def _wait(jobs: Jobs, job_id: str) -> dict:
    for _ in range(200):
        job = jobs.get(job_id)
        assert job is not None
        if job["status"] in ("done", "failed") and job.get("finished"):
            return job
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def test_submit_returns_at_once_and_publishes_progress_then_result() -> None:
    jobs = Jobs()

    def work(progress):  # type: ignore[no-untyped-def]
        time.sleep(0.05)
        progress("half way")
        return {"answer": 42}

    job = jobs.submit("demo", {}, work)
    assert job["status"] in ("queued", "running")  # the caller is not kept waiting
    sub = jobs.subscribe(job["id"])
    done = _wait(jobs, job["id"])
    assert done["status"] == "done" and done["result"] == {"answer": 42} and done["progress"] == ["half way"]
    seen = []
    while not sub.empty():
        seen.append(sub.get()["status"])
    assert seen[-1] == "done"


def test_a_failing_job_reports_why() -> None:
    jobs = Jobs()

    def work(progress):  # type: ignore[no-untyped-def]
        raise RuntimeError("no lake")

    done = _wait(jobs, jobs.submit("demo", {}, work)["id"])
    assert done["status"] == "failed" and "no lake" in done["error"]
