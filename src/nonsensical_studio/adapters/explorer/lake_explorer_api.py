"""The lake explorer (docs/data-lake.md, "The Explorer"): one page, a catalog tree, a SQL editor with BM25, ANN
and hybrid search, results with media, and an Inspector per row. Localhost only, read-only. The read-only routes
marked `@mcp.tool` are also MCP tools at /mcp, for coding agents; writes stay with the owner."""

import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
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
from nonsensical_studio.domain.animation.takes import CATEGORIES
from nonsensical_studio.ports import LakeQuery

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


def _plain(value: Any) -> Any:
    """JSON-safe: dates, paths and numpy values as strings."""
    return json.loads(json.dumps(value, default=str))


@contextmanager
def _bad_request(code: int = 400) -> Iterator[None]:
    try:
        yield
    except ValueError as e:
        raise HTTPException(code, str(e)) from e


def create_app(
    q: LakeQuery, projects: Path | None = None, root: Path | None = None, machine: Path | None = None
) -> FastAPI:
    app = FastAPI(title="Lake explorer")
    app.state.mcp = mcp = app.mcp(mask_error_details=False)  # an agent sees why a query failed
    jobs = Jobs()

    def accepted(job: dict[str, Any]) -> JSONResponse:
        """Asynchronous request-reply: 202 + job id; poll the status URL or subscribe to its events."""
        url = f"/api/jobs/{job['id']}"
        body = {"id": job["id"], "status": job["status"], "status_url": url, "events_url": url + "/events"}
        return JSONResponse(body, status_code=202, headers={"Location": url})

    @app.post("/api/jobs/query", status_code=202)
    def submit_query(body: Sql) -> JSONResponse:
        return accepted(jobs.submit("query", {"sql": body.sql}, lambda progress: _plain(q.query(body.sql))))

    @app.post("/api/jobs/lake", status_code=202)
    def submit_lake() -> JSONResponse:
        """Rebuild the lake (`just lake`) in the background at low priority, then re-read it."""
        if any(j["kind"] == "lake" and j["status"] not in DONE for j in jobs.jobs.values()):
            raise HTTPException(409, "a lake build is already running")

        def work(progress: Any) -> Any:
            proc = subprocess.Popen([sys.executable, "-m", "nonsensical_studio", "lake"], cwd=root or Path.cwd(),
                                    env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    preexec_fn=lambda: os.nice(19))  # fmt: skip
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

    @mcp.tool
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
        if (job := jobs.get(job_id)) is None:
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

    @mcp.tool
    @app.get("/api/catalog")
    def catalog() -> list[dict[str, Any]]:
        """Every lake table (bronze history, silver feature store, OBT views) with its columns."""
        return q.catalog()

    @app.post("/api/refresh")
    def refresh() -> list[dict[str, Any]]:
        getattr(q, "refresh", lambda: None)()
        return q.catalog()

    @app.get("/api/table/{schema}/{table}")
    def table(schema: str, table: str) -> dict[str, Any]:
        if (schema, table) not in {(t["schema"], t["table"]) for t in q.catalog()}:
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
        with _bad_request():
            result = q.query(body.sql)
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY.open("a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "sql": body.sql, "rows": len(result["rows"]),
                                "ms": result["ms"]}) + "\n")  # fmt: skip
        return _plain(result)

    @mcp.tool
    def lake_query(sql: str) -> dict[str, Any]:
        """Read-only DuckDB SQL over bronze.*, feature_store.* and the OBT views, plus bm25(), ann() and hybrid()."""
        return run(Sql(sql=sql))

    @app.post("/api/corpus")
    def corpus(body: Corpus) -> dict[str, Any]:
        with _bad_request():
            return _plain(facets(q, body.level, body.filters))

    @app.get("/api/grains")
    def list_grains() -> list[str]:
        return grains(q)

    @app.post("/api/map")
    def map_(body: Corpus) -> dict[str, Any]:
        with _bad_request():
            return _plain(embedding_map(q, body.level, body.filters, body.search))

    def _project(name: str) -> Path:
        if projects is None or "/" in name or name.startswith("."):
            raise HTTPException(404, "unknown project")
        if not (projects / name / "takes" / "manifest.jsonl").exists():
            raise HTTPException(404, "unknown project")
        return projects / name

    @mcp.tool
    @app.get("/api/shorts")
    def list_shorts() -> list[str]:
        """Every project with takes."""
        return short_projects(projects) if projects else []

    @mcp.tool
    @app.get("/api/shorts/{project}")
    def shorts(project: str) -> dict[str, Any]:
        """A project's shots with every take, its gate and judge verdicts and the owner's labels."""
        return _plain(compare(q, _project(project)))

    @mcp.tool
    @app.get("/api/trajectory/{topic}")
    def trajectory(topic: str, shot: int | None = None) -> list[dict[str, Any]]:
        """What the agent did on a topic or one shot, step by step: tool, why, result and model calls per run."""
        from nonsensical_studio.adapters.machine.store import SqliteMachine

        if machine is None or not machine.exists():
            raise HTTPException(404, "no machine.db")
        return _plain(SqliteMachine(machine).trajectory(topic, shot))

    render_lock = threading.Lock()

    def _version(path: Path, version: str) -> tuple[dict[int, str], Path]:
        with _bad_request(404):
            lineup = lineup_of(path, version)
        return lineup, version_file(path, version, lineup)

    def _timeline(path: Path, lineup: dict[int, str], out: Path) -> list[dict[str, Any]]:
        from nonsensical_studio.adapters.project.lineup_project import LineupProject
        from nonsensical_studio.adapters.render.ffprobe import duration
        from nonsensical_studio.application.render.plan_timeline import plan_timeline

        shots = plan_timeline(LineupProject(path, lineup, out), duration, animated=True).shots
        return [{"shot": i, "start": round(s.start, 2), "end": round(s.end, 2), "take": lineup.get(i),
                 "how": "exact" if lineup.get(i) else "still"} for i, s in enumerate(shots, start=1)]  # fmt: skip

    @app.post("/api/jobs/render", status_code=202)
    def submit_render(body: VersionRef) -> JSONResponse:
        """Render one version (its takes, plus whatever narration, music and captions exist) to build/versions/."""
        path = _project(body.project)
        lineup, out = _version(path, body.version)

        def work(progress: Any) -> Any:
            from nonsensical_studio.adapters.project.lineup_project import LineupProject
            from nonsensical_studio.adapters.render.ffmpeg_renderer import ffmpeg_render
            from nonsensical_studio.adapters.render.ffprobe import duration
            from nonsensical_studio.application.render.render_video import render_video

            with render_lock:  # one ffmpeg render at a time
                if not out.exists():
                    out.parent.mkdir(parents=True, exist_ok=True)
                    progress(f"rendering {body.version}: {len(lineup)} takes")
                    render_video(LineupProject(path, lineup, out), duration, ffmpeg_render, animated=True)
            return {"file": out.name}

        return accepted(jobs.submit("render", {"project": body.project, "version": body.version}, work))

    @app.get("/api/shorts/{project}/review")
    def review_state(project: str, version: str = "current") -> dict[str, Any]:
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
        if body.category not in CATEGORIES:
            raise HTTPException(400, f"unknown category {body.category}")
        path = _project(project)
        lineup, out = _version(path, body.version)
        if not out.exists():
            raise HTTPException(400, "render this version first")
        shots = _timeline(path, lineup, out)
        shot = next((s for s in shots if s["start"] <= body.at < s["end"]), shots[-1])
        with _bad_request():
            return review(path, Path("versions") / out.name, body.at, shot, body.note.strip(), body.category)

    @app.post("/api/shorts/{project}/choose")
    def choose_short(project: str, body: Choice) -> dict[str, Any]:
        """The only write: the owner's choice goes to the project's clips/ and manifest, never to the lake."""
        with _bad_request():
            changed = choose(_project(project), body.lineup, body.source)
        return {"changed": changed, "note": "Run `just lake` to bring the lake up to date."}

    @app.get("/api/history")
    def history() -> list[dict[str, Any]]:
        lines = HISTORY.read_text().splitlines()[-200:] if HISTORY.exists() else []
        return [json.loads(line) for line in reversed(lines)]

    @mcp.tool
    @app.get("/api/saved")
    def saved() -> list[dict[str, str]]:
        """The current version of each saved query (bronze.brz_query, built by `just lake`)."""
        with _bad_request(404):
            rows = q.query("SELECT title, query_id, sql FROM bronze.brz_query WHERE is_current ORDER BY query_id")
        return [{"name": t, "file": i, "sql": s} for t, i, s in rows["rows"]]

    @app.get("/api/entity/{ident:path}")
    def entity(ident: str) -> dict[str, Any]:
        return _plain(inspect(q, ident))

    @app.get("/media/{ident:path}")
    def media(ident: str) -> FileResponse:
        """A lake file by key (raw/..., processed/...) or by media id; Range requests work, so video can seek."""
        key = ident
        if not ident.startswith(("raw/", "processed/")):
            if not (row := resolve(q, ident)):
                raise HTTPException(404, "unknown media")
            key = row["object_key"]
        try:
            path = q.media_path(key)
        except (ValueError, FileNotFoundError, OSError) as e:
            raise HTTPException(404, str(e)) from e
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=kind, headers={"Cache-Control": "max-age=3600"})

    return app
