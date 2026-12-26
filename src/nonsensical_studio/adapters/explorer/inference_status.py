"""Live view of inference on this machine (docs/data-lake.md, "Jobs tab"): our model workers and studio jobs from
`ps`, each running job's latest log lines and takes, estimates from logs/timings.jsonl, and swap in use (the real
speed limit here, see CLAUDE.md)."""

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.project.contract_files import read_jsonl
from nonsensical_studio.domain.animation.takes import latest
from nonsensical_studio.domain.explorer.inference import (
    STEP_OF,
    classify,
    elapsed_seconds,
    estimate,
    gpu_stats,
    headline,
    job_dag,
    job_progress,
    memory_level,
    verdict,
)
from nonsensical_studio.models.animation.contracts import TakeEvent

Row = dict[str, Any]


def _ps() -> list[tuple[int, int, str, float, str]]:
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,etime=,%cpu=,command="], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) == 5:
            rows.append((int(parts[0]), int(parts[1]), parts[2], float(parts[3]), parts[4]))
    return rows


def _tail(path: Path, n: int) -> list[str]:
    if not path.exists():
        return []
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 20000))
        lines = f.read().decode(errors="replace").replace("\r", "\n").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and "it/s]" not in ln and "s/it]" not in ln][-n:]


def _progress(path: Path) -> str | None:
    """The newest tqdm bar in a log, e.g. ' 45%|████▌     | 18/40 [12:01<14:40, 40.0s/it]'."""
    if not path.exists():
        return None
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 4000))
        bars = re.findall(r"\d+%\|[^\r\n]*?\]", f.read().decode(errors="replace"))
    return bars[-1] if bars else None


def _swap() -> str | None:
    out = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    used, total = re.search(r"used = ([\d.]+)M", out), re.search(r"total = ([\d.]+)M", out)
    return f"{float(used.group(1)) / 1024:.1f} of {float(total.group(1)) / 1024:.1f} GB" if used and total else None


def _swap_gb() -> tuple[float | None, float | None]:
    out = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    used, total = re.search(r"used = ([\d.]+)M", out), re.search(r"total = ([\d.]+)M", out)
    return (
        (round(float(used.group(1)) / 1024, 1), round(float(total.group(1)) / 1024, 1))
        if used and total
        else (None, None)
    )


def _gpu() -> Row | None:
    ioreg = subprocess.run(["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"], capture_output=True, text=True)
    total = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
    return gpu_stats(ioreg.stdout, int(total or 0))


def _in_clips(take: Path, shot: int | None) -> bool:
    """Is this take what clips/NN.mp4 holds now (same size and bytes)?"""
    if shot is None:
        return False
    clip = take.parent.parent.parent / "clips" / f"{int(shot):02d}.mp4"
    return clip.exists() and clip.stat().st_size == take.stat().st_size and clip.read_bytes() == take.read_bytes()


def _picks_since(project: Path, started: float) -> list[int]:
    manifest = project / "takes" / "manifest.jsonl"
    if not manifest.exists():
        return []
    shots = []
    for line in manifest.read_text().splitlines()[-60:]:
        e = json.loads(line) if line.strip() else {}
        clip = Path(e.get("clip", ""))
        if e.get("event") == "pick" and clip.exists() and clip.stat().st_mtime >= started and e.get("shot"):
            shots.append(int(e["shot"]))
    return shots


def latest_takes(projects: Path, timings: list[Row], n: int = 20) -> list[Row]:
    """The newest takes across projects, with when they finished (file time), how long Wan took (the Wan timing
    logged within 10 minutes before the file), scores, gate problems, the judge's verdict, picks and labels."""
    rows: list[Row] = []
    wan = [t for t in timings if str(t.get("model", "")).startswith("wan")]
    for manifest in projects.glob("*/takes/manifest.jsonl"):
        for t in latest(read_jsonl(manifest, TakeEvent)).values():
            clip = Path(t["clip"])
            if not clip.exists() or "key" not in t:
                continue
            done = clip.stat().st_mtime
            took = [w for w in wan if 0 <= done - w["ts"] < 600 or 0 <= w["ts"] - done < 600]
            judge = t.get("judge") or {}
            rows.append({
                "project": manifest.parent.parent.name, "shot": t.get("shot"), "seed": t.get("seed"),
                "key": t.get("key"), "file": clip.name, "frames": t.get("frames"), "finished": done,
                "took": round(min(took, key=lambda w: abs(w["ts"] - done))["seconds"]) if took else None,
                "scores": t.get("scores") or {}, "problems": t.get("problems") or [],
                "judge": judge.get("passed"), "judge_categories": judge.get("categories") or [],
                "judge_reason": judge.get("reason") or judge.get("reasons"), "picked": bool(t.get("picked")),
                "label": t.get("label"), "note": t.get("note"), "prompt": (t.get("prompt") or "")[:400],
                "in_short": _in_clips(clip, t.get("shot")),
            })  # fmt: skip
            rows[-1]["verdict"] = verdict(rows[-1])
    return sorted(rows, key=lambda r: r["finished"])[-n:][::-1]


def status(studio: Path, projects: Path) -> Row:
    logs = studio / "logs"
    timings = []
    if (logs / "timings.jsonl").exists():
        for line in (logs / "timings.jsonl").read_text().splitlines()[-2000:]:
            try:
                timings.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    procs = _ps()
    ours = []
    for pid, ppid, etime, cpu, command in procs:
        row = classify(command)
        if row is None or command.startswith(("bash ", "/bin/zsh", "caffeinate")):
            continue
        secs = elapsed_seconds(etime)
        row |= {
            "pid": pid,
            "ppid": ppid,
            "elapsed": secs,
            "cpu": cpu,
            "estimate": estimate(timings, row["timing_model"], secs),
        }
        ours.append(row)
    jobs = [r for r in ours if r["what"].startswith("studio:")]
    for job in jobs:
        step = job["what"].split(": ")[1]
        log = logs / f"{job['project']}-{step}.log"
        job["log"] = _tail(log, 8)
        job["progress"] = _progress(log)
        job["workers"] = [r for r in ours if r["ppid"] == job["pid"]]
        manifest = projects / (job["project"] or "") / "takes" / "manifest.jsonl"
        if manifest.exists():
            recent = [json.loads(x) for x in manifest.read_text().splitlines()[-40:] if x.strip()]
            job["takes"] = [
                {"clip": e["clip"].split("takes/")[-1], "problems": e.get("problems"),
                 "judge": (e.get("judge") or {}).get("passed")}
                for e in recent if e.get("event") == "take"
            ][-5:]  # fmt: skip
    loose = [r for r in ours if not r["what"].startswith("studio:") and all(r not in j["workers"] for j in jobs)]
    waiting = [{"pid": p, "elapsed": elapsed_seconds(e), "script": c.split("/")[-1]}
               for p, _, e, _, c in procs if re.search(r"after_\w+\.sh", c)]  # fmt: skip
    recent = [t for t in timings if t.get("model") not in ("ffmpeg",)][-12:][::-1]
    takes = latest_takes(projects, timings, 40)
    now = time.time()
    for job in jobs:  # plain progress: which shots, take n of N, a chip per take
        started = now - job["elapsed"]
        mine = [t for t in takes if t["project"] == job["project"] and t["finished"] >= started][::-1]
        worker = next((w for w in job["workers"] if w.get("timing_model") in STEP_OF), None)
        step = STEP_OF.get(worker["timing_model"]) if worker else ("Judge" if job["workers"] else None)
        job["started"] = started
        job["step"] = step
        job["estimate"] = worker.get("estimate") if worker else None
        job["plan"] = job_progress(job.get("args", ""), mine, step) if job["what"] == "studio: animate" else None
        if job["what"] == "studio: animate":
            kinds = {"wan2.2-ti2v-5b": "wan", "clip-scorer": "score"}
            w = job["workers"][0] if job["workers"] else None
            running = None
            if w:
                kind = kinds.get(w.get("timing_model") or "", "claude" if "Claude" in w["what"] else "other")
                running = {"kind": kind, "shot": w.get("shot")}
            wan_since = any(str(t.get("model", "")).startswith("wan") and t["ts"] >= started for t in timings)
            eval_done = bool(mine) or wan_since or bool(running and running["kind"] in ("wan", "score"))
            picked = _picks_since(projects / job["project"], started)
            job["dag"] = job_dag(job.get("args", ""), mine, picked, running, eval_done)
    swap = _swap_gb()
    line = headline(jobs[0] if jobs else None, takes[0] if takes else None, now)
    first = jobs[0] if jobs else None
    if first and first.get("dag") and first["dag"][0]["steps"][1]["state"] == "running":
        shots = ", ".join(lane["name"].lower() for lane in first["dag"][1:])
        line = f"Getting ready to animate {shots}: first checking that the judge still fails the takes you flagged."
    return {
        "headline": line,
        "memory": {"level": memory_level(*swap), "used_gb": swap[0], "total_gb": swap[1]},
        "latest": takes[:8],
        "jobs": jobs,
        "workers": loose,
        "waiting": waiting,
        "swap": _swap(),
        "gpu": _gpu(),
        "recent": recent,
        "takes": latest_takes(projects, timings),
        "now": time.time(),
    }
