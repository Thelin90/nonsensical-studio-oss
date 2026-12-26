"""What is running, in words (docs/data-lake.md, "Jobs tab"): a process's command line -> which model or step,
for which project and shot; elapsed time parsing; and an estimate from past timings."""

import re
from datetime import datetime
from statistics import median
from typing import Any

Row = dict[str, Any]

# (pattern in the command line, what it is, the timings.jsonl model name used for estimates)
KINDS: tuple[tuple[str, str, str | None], ...] = (
    (r"wan_worker\.py", "Wan 2.2 TI2V-5B: image -> video", "wan2.2-ti2v-5b"),
    (r"clip_score_worker\.py", "Gate scoring: CLIP, OWLv2, SAM 2, optical flow", "clip-scorer"),
    (r"clip_embed_worker\.py", "CLIP embeddings for search", None),
    (r"flux|mflux", "FLUX.1 schnell: text -> image", "flux-schnell"),
    (r"qwen.*edit|edit_worker\.py", "Qwen image edit: still edits", None),
    (r"chatterbox", "Chatterbox: narration voice", "chatterbox"),
    (r"ace.?step", "ACE-Step: music bed", None),
    (r"whisper", "Whisper: caption timing", "whisper"),
    (r"\bclaude\b.* -p\b", "Claude: judge or thinker", None),
    (r"-m nonsensical_studio (animate|make|render|lake|eval-gate|think|music|voice|shots)(?=\s|$)", "studio job", None),
)


def classify(command: str) -> Row | None:
    """None for anything that is not ours."""
    for pattern, what, timing in KINDS:
        if re.search(pattern, command):
            row: Row = {"what": what, "timing_model": timing}
            if what == "studio job":
                step = re.search(r"-m nonsensical_studio (\S+)\s*(.*)", command)
                if step:
                    row["what"] = f"studio: {step.group(1)}"
                    row["args"] = step.group(2)[:160]
            project = re.search(r"projects/([\w-]+)/", command) or re.search(
                r"-m nonsensical_studio \S+ (\w[\w-]*)", command
            )
            shot = re.search(r"shots/(\d{2})\.png", command)
            row["project"] = project.group(1) if project else None
            row["shot"] = int(shot.group(1)) if shot else None
            return row
    return None


def elapsed_seconds(etime: str) -> int:
    """ps etime: [[dd-]hh:]mm:ss."""
    days, _, rest = etime.strip().rpartition("-")
    parts = [int(p) for p in rest.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts
    return (int(days) if days else 0) * 86400 + h * 3600 + m * 60 + s


def estimate(timings: list[Row], model: str | None, elapsed: int, last: int = 8) -> Row | None:
    """Median of the last runs of this model (same tag as the newest) -> typical length and time left."""
    if not model:
        return None
    runs = [t for t in timings if t.get("model") == model and t.get("ok")]
    if not runs:
        return None
    tag = runs[-1].get("tag")
    same = [t["seconds"] for t in runs if t.get("tag") == tag][-last:]
    typical = median(same)
    return {"typical": round(typical), "left": max(0, round(typical - elapsed)), "runs": len(same), "tag": tag}


def gpu_stats(ioreg: str, total_bytes: int) -> Row | None:
    """Apple GPU load from `ioreg -c IOAccelerator` PerformanceStatistics (no sudo): how busy it is and how much of
    the unified memory it holds. Per-process GPU use is not available without powermetrics (sudo)."""
    stats = dict(re.findall(r'"([^"]+)"=(\d+)', ioreg.split('"PerformanceStatistics"', 1)[-1].split("}", 1)[0]))
    if "Device Utilization %" not in stats:
        return None
    gb = 1024**3
    return {
        "busy": int(stats["Device Utilization %"]),
        "renderer": int(stats.get("Renderer Utilization %", 0)),
        "memory_gb": round(int(stats.get("In use system memory", 0)) / gb, 1),
        "allocated_gb": round(int(stats.get("Alloc system memory", 0)) / gb, 1),
        "total_gb": round(total_bytes / gb, 1),
    }


# ---------- plain words for the Jobs tab (docs/data-lake.md, "Jobs tab") ----------
# gate problem texts (domain/animation/clip_quality.py) by their opening words, and judge / owner categories
# (domain/animation/takes.py)
GATE_WORDS: tuple[tuple[str, str], ...] = (
    ("the missing part or red", "the missing part or red shapes appear"),
    ("the missing part appeared", "the missing part grows back"),
    ("head or red shapes appeared", "a head or red shapes appear"),  # older logs
    ("a head appeared", "the head grows back"),
    ("drifted from the picture", "it drifts away from the picture"),
    ("barely moves", "almost nothing moves"),
    ("nothing really moves", "almost nothing moves"),
    ("too chaotic", "too much chaotic motion"),
    ("the subject changed shape", "the body changes shape"),
)
CATEGORY_WORDS = {
    "head_regrowth": "the head grows back",
    "shape_change": "the body changes shape",
    "frozen": "almost nothing moves",
    "missing_action": "the action does not happen",
    "limb_loss": "limbs melt or vanish",
    "intruder": "something extra appears in the frame",
    "steam": "steam or smoke where it should not be",
    "blur": "a blurry patch",
    "chaos": "too much chaotic motion",
    "caption": "a caption problem",
    "unnatural_hands": "hands or arms move unnaturally",
}
STEPS = ("Generate video", "Check", "Judge", "Save")
STEP_OF = {"wan2.2-ti2v-5b": "Generate video", "clip-scorer": "Check"}


def _gate_words(problems: list[str]) -> list[str]:
    words: list[str] = []
    for p in problems:
        word = next((w for start, w in GATE_WORDS if p.startswith(start)), p.split(" (")[0])
        if word not in words:
            words.append(word)
    return words


def verdict(take: Row) -> Row:
    """One plain verdict per take: the owner's label first, then the judge, then the gate."""
    if label := take.get("label"):
        good = label == "good"
        return {"ok": good, "by": "you", "text": "you marked it good" if good else CATEGORY_WORDS.get(label, label)}
    if take.get("judge") is False:
        cats = [CATEGORY_WORDS.get(c, c.replace("_", " ")) for c in take.get("judge_categories") or []]
        return {"ok": False, "by": "judge", "text": "; ".join(cats) or "the judge failed it"}
    problems = _gate_words(take.get("problems") or [])
    if problems:
        return {"ok": False, "by": "check", "text": "; ".join(problems)}
    if take.get("judge") is True:
        return {"ok": True, "by": "judge", "text": "passed the checks and the judge"}
    if take.get("scores"):
        return {"ok": True, "by": "check", "text": "passed the checks (not judged yet)"}
    return {"ok": None, "by": None, "text": "not checked yet"}


def _plan(args: str) -> tuple[list[int], int]:
    """(shots, takes per shot) from `animate <project> 9 --candidates 3`; shots come before the options."""
    words = args.split()
    opts = next((i for i, w in enumerate(words[1:], 1) if w.startswith("--")), len(words))
    flag = words.index("--candidates") if "--candidates" in words else -1
    per_shot = int(words[flag + 1]) if 0 <= flag < len(words) - 1 and words[flag + 1].isdigit() else 3
    return [int(w) for w in words[1:opts] if w.isdigit()], per_shot


def job_progress(args: str, takes: list[Row], step: str | None) -> Row:
    """`animate <project> 9 --candidates 3` + the takes made since the job started -> shots, take n of N, chips."""
    shots, per_shot = _plan(args)
    total = per_shot * max(1, len(shots))
    chips = [{"state": "done", **verdict(t)} for t in takes]
    if step and len(chips) < total:
        chips.append({"state": "running", "ok": None, "text": step.lower()})
    chips += [{"state": "waiting", "ok": None, "text": "waiting"} for _ in range(total - len(chips))]
    return {"shots": shots, "take": min(len(takes) + (1 if step else 0), total), "of": total, "chips": chips[:total]}


def memory_level(used_gb: float | None, total_gb: float | None) -> str:
    share = used_gb / total_gb if used_gb and total_gb else 0
    return "full" if share > 0.95 else "tight" if share > 0.8 else "ok"


def _clock(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def _minutes(seconds: int) -> str:
    m = max(1, round(seconds / 60))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60} min"


def headline(job: Row | None, last_take: Row | None, now: float) -> str:
    """The one sentence at the top of the Jobs tab."""
    if job is None:
        return "Nothing is running." + (
            f" The last take finished at {_clock(last_take['finished'])}." if last_take else ""
        )
    what = job["what"].replace("studio: ", "")
    verb = {"animate": "Animating", "make": "Making", "lake": "Building the lake", "render": "Rendering"}.get(
        what, what
    )
    p = job.get("plan") or {}
    shots = p.get("shots") or []
    target = (f" shot {', '.join(map(str, shots))}" if shots else "") + (
        f" of {job['project'].replace('-', ' ')}" if job.get("project") else ""
    )
    take = f": take {p['take']} of {p['of']}" if p.get("of") else ""
    est = job.get("estimate") or {}
    left = est.get("left")
    when = f", about {_minutes(left)} left (done around {_clock(now + left)})" if left else ""
    when = when or (", taking longer than usual" if est else "")
    return f"{verb}{target}{take}{when}."


def job_dag(args: str, takes: list[Row], picks: list[int], running: Row | None, eval_done: bool) -> list[Row]:
    """The animate job as lanes of steps (docs/data-lake.md, "Jobs tab"). takes: the job's take records in order
    (each with shot and verdict fields), picks: shots picked since the start, running: {"kind": "wan" | "score" |
    "claude", "shot": int | None} for the worker running now. Each step: {label, state, gpu, note}, state one of
    done, failed, running, waiting, skipped."""
    plan = job_progress(args, [], None)
    per_shot = _plan(args)[1]
    kind = (running or {}).get("kind")
    check = "done" if eval_done else "running" if kind == "claude" else "waiting"
    pre = [
        {"label": "Prompt lint", "state": "done", "gpu": False, "note": "risky words checked"},
        {"label": "Judge vs your labels", "state": check, "gpu": False,
         "note": "the judge must still fail every take you flagged, or the job stops"},
    ]  # fmt: skip
    lanes: list[Row] = [{"name": "Before animating", "steps": pre}]
    for shot in plan["shots"]:
        mine = [t for t in takes if t.get("shot") == shot]
        steps: list[Row] = []
        for n in range(per_shot):
            if n < len(mine):
                v = verdict(mine[n])
                steps.append({"label": f"Take {n + 1}", "state": "done" if v["ok"] else "failed", "gpu": False,
                              "note": v["text"], "file": mine[n].get("file")})  # fmt: skip
                continue
            current = (
                eval_done and running is not None and n == len(mine) and _lane_is_current(shot, plan, takes, running)
            )
            what = {"wan": "generating video", "score": "automatic check", "claude": "Claude judge"}.get(kind or "", "")
            steps.append({"label": f"Take {n + 1}", "state": "running" if current else "waiting",
                          "gpu": current and kind in ("wan", "score"), "note": what if current else ""})  # fmt: skip
        done = len(mine) >= per_shot
        pick = "done" if shot in picks else "running" if done and running is None else "waiting"
        steps.append({"label": "Pick the best", "state": pick, "gpu": False,
                      "note": "the best take that passed goes into clips/"})  # fmt: skip
        lanes.append({"name": f"Shot {shot}", "steps": steps})
    return lanes


def _lane_is_current(shot: int, plan: Row, takes: list[Row], running: Row) -> bool:
    if running.get("shot") is not None:
        return bool(running["shot"] == shot)
    # a scorer or judge has no shot on its command line: it works on the first shot that is not finished
    per = max(1, len(plan["chips"]) // max(1, len(plan["shots"])))
    unfinished = [s for s in plan["shots"] if len([t for t in takes if t.get("shot") == s]) < per]
    return bool(unfinished and unfinished[0] == shot)
