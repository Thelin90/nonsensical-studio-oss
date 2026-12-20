"""The lake explorer (docs/data-lake.md, "Explore and query"): one page, a catalog tree, a SQL editor with BM25, ANN
and hybrid search, results with media, and an Inspector per row. Localhost only, read-only."""

import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from nonsensical_studio.adapters.explorer.job_runner import DONE, Jobs
from nonsensical_studio.application.explorer.compare_shorts import (
    choose,
    compare,
    lineup_of,
    notes,
    review,
    version_file,
)
from nonsensical_studio.application.explorer.compare_shorts import projects as short_projects
from nonsensical_studio.application.explorer.explore_corpus import embedding_map, facets, grains
from nonsensical_studio.application.explorer.inspect_entity import inspect, resolve
from nonsensical_studio.ports.lake.lake_query import LakeQuery

PAGE = Path(__file__).with_name("lake_explorer.html")
HISTORY = Path.home() / ".cache" / "nonsensical-lake" / "query-history.jsonl"


class Sql(BaseModel):
    sql: str


class Choice(BaseModel):
    lineup: dict[int, str]
    source: str = "explorer"


class Note(BaseModel):
    at: float
    note: str
    category: str
    version: str = "current"


class VersionRef(BaseModel):
    project: str
    version: str


class Corpus(BaseModel):
    level: str = "obt_videos"
    filters: dict[str, dict[str, Any]] = {}
    search: str | None = None


def saved_queries(files: list[Path]) -> list[dict[str, str]]:
    """queries/*.sql; the first line '-- title' names it."""
    out = []
    for path in files:
        text = path.read_text()
        first = text.splitlines()[0] if text else ""
        out.append({"name": first.removeprefix("--").strip() or path.stem, "file": path.name, "sql": text})
    return out


def create_app(q: LakeQuery, queries: list[Path], projects: Path | None = None, root: Path | None = None) -> FastAPI:
    app = FastAPI(title="Lake explorer")
    jobs = Jobs()

    # ---------- asynchronous request-reply: submit -> 202 + job id; poll GET or subscribe to events ----------
    def accepted(job: dict[str, Any]) -> JSONResponse:
        url = f"/api/jobs/{job['id']}"
        return JSONResponse(
            {"id": job["id"], "status": job["status"], "status_url": url, "events_url": url + "/events"},
            status_code=202,
            headers={"Location": url},
        )

    @app.post("/api/jobs/query", status_code=202)
    def submit_query(body: Sql) -> JSONResponse:
        def work(progress: Any) -> Any:
            return json.loads(json.dumps(q.query(body.sql), default=str))

        return accepted(jobs.submit("query", {"sql": body.sql}, work))

    @app.post("/api/jobs/lake", status_code=202)
    def submit_lake() -> JSONResponse:
        """Rebuild the lake (`just lake`) in the background at low priority, then re-read it."""
        if any(j["kind"] == "lake" and j["status"] not in DONE for j in jobs.jobs.values()):
            raise HTTPException(409, "a lake build is already running")

        def work(progress: Any) -> Any:
            proc = subprocess.Popen(
                [sys.executable, "-m", "nonsensical_studio", "lake"],
                cwd=root or Path.cwd(),
                env=os.environ.copy(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                preexec_fn=lambda: os.nice(19),
            )
            assert proc.stdout is not None
            lines = []
            for line in proc.stdout:
                if line.strip() and "WARN" not in line:
                    lines.append(line.rstrip())
                    progress(line.rstrip())
            if proc.wait() != 0:
                raise RuntimeError(lines[-1] if lines else f"exit {proc.returncode}")
            getattr(q, "refresh", lambda: None)()
            return {"report": lines[-30:]}

        return accepted(jobs.submit("lake", {}, work))

    @app.get("/take/{project}/{shot}/{name}")
    def take_file(project: str, shot: str, name: str) -> FileResponse:
        """A take straight from the project (new takes are not in the lake yet)."""
        path = _project(project) / "takes" / shot / name
        if not (shot.isdigit() and name.endswith(".mp4") and "/" not in name and path.exists()):
            raise HTTPException(404, "no such take")
        return FileResponse(path, media_type="video/mp4")

    @app.get("/api/words")
    def words() -> dict[str, Any]:
        """Plain words for verdicts, shared by every page (domain/explorer/inference.py)."""
        from nonsensical_studio.domain.explorer.inference import CATEGORY_WORDS, GATE_WORDS

        return {"categories": CATEGORY_WORDS, "gate": GATE_WORDS}

    @app.get("/api/inference")
    def inference() -> dict[str, Any]:
        """Model workers and studio jobs running on this machine, plus the explorer's own jobs."""
        from nonsensical_studio.adapters.explorer.inference_status import status

        if projects is None:
            raise HTTPException(404, "no projects folder")
        return status(projects.parent, projects) | {"explorer": jobs.recent(10)}

    @app.get("/api/jobs")
    def list_jobs() -> list[dict[str, Any]]:
        return jobs.recent()

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str) -> dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "unknown job")
        return job

    @app.get("/api/jobs/{job_id}/events")
    def job_events(job_id: str) -> StreamingResponse:
        """Server-sent events: one `data:` line per status or progress change, closed when the job ends."""
        if jobs.get(job_id) is None:
            raise HTTPException(404, "unknown job")
        sub = jobs.subscribe(job_id)

        def stream() -> Any:
            try:
                while True:
                    try:
                        event = sub.get(timeout=15)
                    except Exception:
                        yield ": keep-alive\n\n"
                        continue
                    yield f"data: {json.dumps(event, default=str)}\n\n"
                    if event["status"] in DONE and event.get("finished"):
                        return
            finally:
                jobs.unsubscribe(job_id, sub)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(PAGE, headers={"Cache-Control": "no-store"})

    @app.get("/api/catalog")
    def catalog() -> list[dict[str, Any]]:
        return q.catalog()

    @app.post("/api/refresh")
    def refresh() -> list[dict[str, Any]]:
        getattr(q, "refresh", lambda: None)()
        return q.catalog()

    @app.get("/api/table/{schema}/{table}")
    def table(schema: str, table: str) -> dict[str, Any]:
        names = {(t["schema"], t["table"]) for t in q.catalog()}
        if (schema, table) not in names:
            raise HTTPException(404, "no such table")
        count = q.query(f"SELECT count(*) FROM {schema}.{table}")["rows"][0][0]
        sample = q.query(f"SELECT * FROM {schema}.{table} LIMIT 50")
        try:
            history = q.history(schema, table)
        except Exception as e:  # history is a nice-to-have
            history = [{"operation": f"history unavailable: {e}"}]
        return {"count": count, "sample": sample, "history": history}

    @app.post("/api/query")
    def run(body: Sql) -> dict[str, Any]:
        try:
            result = q.query(body.sql)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY.open("a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "sql": body.sql, "rows": len(result["rows"]),
                                "ms": result["ms"]}) + "\n")  # fmt: skip
        return json.loads(json.dumps(result, default=str))

    @app.post("/api/corpus")
    def corpus(body: Corpus) -> dict[str, Any]:
        try:
            return json.loads(json.dumps(facets(q, body.level, body.filters), default=str))
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.get("/api/grains")
    def list_grains() -> list[str]:
        return grains(q)

    @app.post("/api/map")
    def map_(body: Corpus) -> dict[str, Any]:
        try:
            return json.loads(json.dumps(embedding_map(q, body.level, body.filters, body.search), default=str))
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    def _project(name: str) -> Path:
        if projects is None or "/" in name or name.startswith("."):
            raise HTTPException(404, "unknown project")
        path = projects / name
        if not (path / "takes" / "manifest.jsonl").exists():
            raise HTTPException(404, "unknown project")
        return path

    @app.get("/api/shorts")
    def list_shorts() -> list[str]:
        return short_projects(projects) if projects else []

    @app.get("/api/shorts/{project}")
    def shorts(project: str) -> dict[str, Any]:
        return json.loads(json.dumps(compare(q, _project(project)), default=str))

    render_lock = threading.Lock()

    def _version(path: Path, version: str) -> tuple[dict[int, str], Path]:
        try:
            lineup = lineup_of(path, version)
        except ValueError as e:
            raise HTTPException(404, str(e)) from e
        return lineup, version_file(path, version, lineup)

    def _timeline(path: Path, lineup: dict[int, str], out: Path) -> list[dict[str, Any]]:
        from nonsensical_studio.adapters.project.lineup_project import LineupProject
        from nonsensical_studio.adapters.render.ffprobe import FfprobeProbe
        from nonsensical_studio.application.render.plan_timeline import plan_timeline

        shots = plan_timeline(LineupProject(path, lineup, out), FfprobeProbe(), animated=True).shots
        return [{"shot": i, "start": round(s.start, 2), "end": round(s.end, 2), "take": lineup.get(i),
                 "how": "exact" if lineup.get(i) else "still"} for i, s in enumerate(shots, start=1)]  # fmt: skip

    @app.post("/api/jobs/render", status_code=202)
    def submit_render(body: VersionRef) -> JSONResponse:
        """Render one version (its takes, plus whatever narration, music and captions exist) to build/versions/."""
        path = _project(body.project)
        lineup, out = _version(path, body.version)

        def work(progress: Any) -> Any:
            from nonsensical_studio.adapters.project.lineup_project import LineupProject
            from nonsensical_studio.adapters.render.ffmpeg_renderer import FfmpegRenderer
            from nonsensical_studio.adapters.render.ffprobe import FfprobeProbe
            from nonsensical_studio.application.render.render_video import render_video

            with render_lock:  # one ffmpeg render at a time
                if not out.exists():
                    out.parent.mkdir(parents=True, exist_ok=True)
                    progress(f"rendering {body.version}: {len(lineup)} takes")
                    render_video(LineupProject(path, lineup, out), FfprobeProbe(), FfmpegRenderer(), animated=True)
            return {"file": out.name}

        return accepted(jobs.submit("render", {"project": body.project, "version": body.version}, work))

    @app.get("/api/shorts/{project}/review")
    def review_state(project: str, version: str = "current") -> dict[str, Any]:
        from nonsensical_studio.domain.animation.takes import CATEGORIES

        path = _project(project)
        lineup, out = _version(path, version)
        state = {"version": version, "render": f"versions/{out.name}", "notes": notes(path),
                 "categories": list(CATEGORIES), "rendered": out.exists()}  # fmt: skip
        if out.exists():
            state |= {"video": f"/api/shorts/{project}/video?version={version}&f={out.name}",
                      "shots": _timeline(path, lineup, out)}  # fmt: skip
        return state

    @app.get("/api/shorts/{project}/video")
    def short_video(project: str, version: str = "current") -> FileResponse:
        _, out = _version(_project(project), version)
        if not out.exists():
            raise HTTPException(404, "not rendered yet")
        return FileResponse(out, media_type="video/mp4")

    @app.post("/api/shorts/{project}/review")
    def add_note(project: str, body: Note) -> dict[str, Any]:
        """The owner's timed note: labels the take on screen at that time in this version (as `just review`)."""
        from nonsensical_studio.domain.animation.takes import CATEGORIES

        if body.category not in CATEGORIES:
            raise HTTPException(400, f"unknown category {body.category}")
        path = _project(project)
        lineup, out = _version(path, body.version)
        if not out.exists():
            raise HTTPException(400, "render this version first")
        shots = _timeline(path, lineup, out)
        shot = next((s for s in shots if s["start"] <= body.at < s["end"]), shots[-1])
        try:
            return review(path, Path("versions") / out.name, body.at, shot, body.note.strip(), body.category)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.post("/api/shorts/{project}/choose")
    def choose_short(project: str, body: Choice) -> dict[str, Any]:
        """The only write: the owner's choice goes to the project's clips/ and manifest, never to the lake."""
        try:
            changed = choose(_project(project), body.lineup, body.source)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        return {"changed": changed, "note": "Run `just lake` to bring the lake up to date."}

    @app.get("/api/history")
    def history() -> list[dict[str, Any]]:
        lines = HISTORY.read_text().splitlines()[-200:] if HISTORY.exists() else []
        return [json.loads(line) for line in reversed(lines)]

    @app.get("/api/saved")
    def saved() -> list[dict[str, str]]:
        return saved_queries(queries)

    @app.get("/api/entity/{ident:path}")
    def entity(ident: str) -> dict[str, Any]:
        return json.loads(json.dumps(inspect(q, ident), default=str))

    @app.get("/media/{ident:path}")
    def media(ident: str) -> FileResponse:
        """A lake file by key (raw/..., processed/...) or by media id; Range requests work, so video can seek."""
        key = ident
        if not ident.startswith(("raw/", "processed/")):
            row = resolve(q, ident)
            if not row:
                raise HTTPException(404, "unknown media")
            key = row["object_key"]
        try:
            path = q.media_path(key)
        except (ValueError, FileNotFoundError, OSError) as e:
            raise HTTPException(404, str(e)) from e
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=kind, headers={"Cache-Control": "max-age=3600"})

    return app
