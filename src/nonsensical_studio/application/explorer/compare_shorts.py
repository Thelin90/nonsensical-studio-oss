"""Shorts and the pick eval (docs/data-lake.md): every version of a project's short, the harness's own lineup, the
current one in clips/, each scored from the OBT and compared with the owner's choices; and the owner's choice,
written back as picks (the only thing the explorer writes, and only to the project, never to the lake)."""

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from nonsensical_studio.application.lake.build_lake import _in_short
from nonsensical_studio.config import LOGS
from nonsensical_studio.domain.animation.takes import latest
from nonsensical_studio.domain.explorer.short_versions import (
    agreement,
    harness_lineup,
    owner_choices,
    preference_pairs,
    versions,
)
from nonsensical_studio.domain.explorer.shot_cost import shot_costs
from nonsensical_studio.domain.project.contract import checked, checked_one
from nonsensical_studio.models.animation.contracts import TakeEvent
from nonsensical_studio.ports import LakeQuery

Row = dict[str, Any]
ROW_KEYS = ("shot", "seed", "uri", "sheet_uri", "claude_judge__passed", "gate_rules__passed", "review__label",
            "review__note", "claude_judge__categories", "gate_rules__problems", "is_picked", "in_short", "picked_by",
            "pick_note", "laion_aesthetic__aesthetic", "clip_drift__drift", "farneback_flow__peak_motion")  # fmt: skip


def _events(project: Path) -> list[Row]:
    manifest = project / "takes" / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text().splitlines() if line.strip()] if manifest.exists() else []
    return checked(rows, TakeEvent, str(manifest))


def _entity(project: Path, clip: str) -> str:
    path = Path(clip)
    return f"{project.name}/{(path.relative_to(project) if path.is_absolute() else path).as_posix()}"


def same_files(project: Path) -> dict[str, str]:
    """entity -> the first-logged entity with identical bytes. A clip logged twice (round1-pick.mp4 and later its
    legacy-NN copy) is one take, so versions do not look different when they are not."""
    import hashlib

    seen: dict[tuple[int, str], str] = {}
    out: dict[str, str] = {}
    by_size: dict[int, list[Path]] = {}
    for c in dict.fromkeys(Path(e["clip"]) for e in _events(project) if e.get("clip")):
        if c.exists():
            by_size.setdefault(c.stat().st_size, []).append(c)
    for size, group in by_size.items():
        for c in group:
            digest = hashlib.sha256(c.read_bytes()).hexdigest() if len(group) > 1 else ""
            out[_entity(project, str(c))] = seen.setdefault((size, digest), _entity(project, str(c)))
    return out


def picks(project: Path) -> list[Row]:
    """Pick events in order, as entity ids, with when they happened (the take file's time if the event has none)."""
    canon = same_files(project)
    out = []
    for e in _events(project):
        if e.get("event") != "pick" or e.get("shot") is None:
            continue
        when = e.get("ts")
        if not when and Path(e["clip"]).exists():
            when = datetime.fromtimestamp(Path(e["clip"]).stat().st_mtime).isoformat(timespec="seconds")
        entity = _entity(project, e["clip"])
        out.append({"shot": int(e["shot"]), "clip": canon.get(entity, entity), "by": e.get("by", "job"), "when": when})
    return out


def current(project: Path) -> dict[int, str]:
    """What the render uses now: the take whose bytes are clips/NN.mp4."""
    takes = list(latest(_events(project)).values())
    canon = same_files(project)
    shots = sorted({int(t["shot"]) for t in takes if t.get("shot") is not None})
    out = {}
    for s in shots:
        clip, _ = _in_short(project, s, [t for t in takes if t.get("shot") == s])
        if not clip:  # a take borrowed from another shot (the hook reusing shot 4's take): match it anywhere
            clip, _ = _in_short(project, s, takes)
        if clip:
            out[s] = canon.get(_entity(project, clip), _entity(project, clip))
    return out


def _metrics(lineup: dict[int, str], rows: dict[str, Row]) -> Row:
    picked = [rows[e] for e in lineup.values() if e in rows]

    def mean(col: str) -> float | None:
        vals = [r[col] for r in picked if r.get(col) is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    judged = [r for r in picked if r.get("claude_judge__passed") is not None]
    gated = [r for r in picked if r.get("gate_rules__passed") is not None]
    return {
        "shots": len(lineup),
        "judge_passed": sum(1 for r in judged if r["claude_judge__passed"]),
        "judged": len(judged),
        "gate_passed": sum(1 for r in gated if r["gate_rules__passed"]),
        "gated": len(gated),
        "owner_flagged": sum(1 for r in picked if r.get("review__label") and r["review__label"] != "good"),
        "aesthetic": mean("laion_aesthetic__aesthetic"),
        "drift": mean("clip_drift__drift"),
        "peak_motion": mean("farneback_flow__peak_motion"),
    }


def compare(q: LakeQuery, project: Path) -> Row:
    events = picks(project)
    result = q.query(f"SELECT * FROM obt_cache.obt_videos WHERE project_id = '{project.name.replace(chr(39), '')}'")
    rows = {r[0]: dict(zip(result["columns"], r, strict=True)) for r in result["rows"]}
    lines = {r[0]: r[1] for r in q.query(
        f"SELECT shot, line FROM feature_store.feat_shot WHERE project_id = '{project.name.replace(chr(39), '')}'"
    )["rows"]}  # fmt: skip
    owner = owner_choices(events)
    special = {"harness": harness_lineup(events), "current": current(project), "stills": {}}
    all_versions = versions(events)
    for v in [*all_versions, *({"id": k, "lineup": lu} for k, lu in special.items())]:
        v["metrics"] = _metrics(v["lineup"], rows)
        v["vs_owner"] = agreement(v["lineup"], owner)
    named = [{"id": k, "by": k, "lineup": lu, "metrics": _metrics(lu, rows), "vs_owner": agreement(lu, owner)}
             for k, lu in special.items()]  # fmt: skip
    renders = sorted(
        ({"file": p.name, "when": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
         for p in (project / "build").glob("*.mp4")), key=lambda r: r["when"],
    )  # fmt: skip
    return {
        "project": project.name,
        "shots": [{"shot": s, "line": lines.get(s, "")} for s in sorted(lines)],
        "versions": all_versions,
        "named": named,
        "owner": owner,
        "pairs": preference_pairs(special["harness"], owner),
        "renders": renders,
        "rows": {e: {k: r.get(k) for k in ROW_KEYS} for e, r in rows.items()},
        "costs": shot_costs(_events(project), _timings()),
    }  # fmt: skip


def _timings() -> list[Row]:
    path = LOGS / "timings.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def projects(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if (p / "takes" / "manifest.jsonl").exists())


def choose(project: Path, lineup: dict[int, str], source: str) -> list[int]:
    """The owner's choice: copy each chosen take into clips/NN.mp4 and log an owner pick (also for shots that
    already match, since agreeing with the harness is an eval label too). Returns the shots whose clip changed."""
    now = datetime.now().isoformat(timespec="seconds")
    changed = []
    with (project / "takes" / "manifest.jsonl").open("a") as log:
        for shot, entity in sorted(lineup.items()):
            take = project / Path(entity).relative_to(project.name)
            if not take.exists() or take.parent.parent.name != "takes":
                raise ValueError(f"not a take of {project.name}: {entity}")
            clip = project / "clips" / f"{shot:02d}.mp4"
            if not clip.exists() or clip.read_bytes() != take.read_bytes():
                shutil.copyfile(take, clip)
                changed.append(shot)
            pick = {"event": "pick", "clip": str(take), "shot": shot, "by": "owner-by-eye", "ts": now,
                    "note": f"chosen in the lake explorer ({source})"}  # fmt: skip
            log.write(json.dumps(checked_one(pick, TakeEvent, str(project / "takes" / "manifest.jsonl"))) + "\n")
    return changed


def notes(project: Path) -> list[Row]:
    """The owner's labels, newest last, with where in which render they were made (if made in the explorer)."""
    return [
        {k: e.get(k) for k in ("shot", "category", "note", "at", "render", "ts", "clip")}
        | {"take": _entity(project, e["clip"])}
        for e in _events(project)
        if e.get("event") == "label" and e.get("by") == "human"
    ]


def review(project: Path, render: Path, seconds: float, shot: Row, note: str, category: str) -> Row:
    """Label the take on screen at this time of this render: the same event as `just review`, plus where."""
    if shot["take"] is None:
        raise ValueError(f"shot {shot['shot']} is a still in this render; there is no take to label")
    take = project / Path(shot["take"]).relative_to(project.name)
    m, s = divmod(int(seconds), 60)
    event = {"event": "label", "clip": str(take), "shot": shot["shot"], "category": category,
             "note": f"{m}:{s:02d} {note}", "by": "human", "at": round(seconds, 2), "render": render.as_posix(),
             "ts": datetime.now().isoformat(timespec="seconds"), "source": "lake explorer"}  # fmt: skip
    manifest = project / "takes" / "manifest.jsonl"
    checked_one(event, TakeEvent, str(manifest))
    with manifest.open("a") as log:
        log.write(json.dumps(event) + "\n")
    return event | {"take": shot["take"], "how": shot["how"]}


def lineup_of(project: Path, version: str) -> dict[int, str]:
    """A version's lineup by id: v1..vN, 'harness' or 'current'."""
    events = picks(project)
    if version == "current":
        return current(project)
    if version == "harness":
        return harness_lineup(events)
    if version == "stills":
        return {}
    found = [v for v in versions(events) if v["id"] == version]
    if not found:
        raise ValueError(f"no version {version}")
    return dict(found[0]["lineup"])


def version_file(project: Path, version: str, lineup: dict[int, str]) -> Path:
    """build/versions/<id>-<hash>.mp4: the hash covers the lineup and the narration, so a stale render is redone."""
    import hashlib

    voice = project / "voice" / "narration.wav"
    key = json.dumps(sorted(lineup.items())) + str(voice.stat().st_mtime if voice.exists() else 0)
    return project / "build" / "versions" / f"{version}-{hashlib.sha1(key.encode()).hexdigest()[:8]}.mp4"
