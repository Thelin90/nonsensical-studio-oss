"""`just lake`: raw files -> bronze (SCD2) -> processed files -> feature store (SCD1). See docs/data-lake.md.

Idempotent and incremental: a file whose checksum is already stored is not converted or uploaded again, an
unchanged row writes nothing, and a table is only rewritten when its content changed.
"""

import hashlib
import json
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.animation.clip_quality import problems
from nonsensical_studio.domain.animation.takes import latest, take_key
from nonsensical_studio.domain.lake.embedding_map import PARAMS as MAP_PARAMS
from nonsensical_studio.domain.lake.embedding_map import build_map
from nonsensical_studio.domain.lake.retention import purge_plan, retire, stored_bytes
from nonsensical_studio.domain.lake.scd import current, history, scd1, scd2
from nonsensical_studio.domain.llm.context import shot_summary, shot_tags, version
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.animation.clip_score import ClipScore
from nonsensical_studio.ports.lake.lake import Lake
from nonsensical_studio.ports.lake.media_codec import MediaCodec

Row = dict[str, Any]
MEDIA_KEY = ("media_id",)
WARN_BYTES = 8 * 1024**3  # R2 free tier is 10 GB; warn at 8
SCORE_GROUP = {
    "regrowth": "red_regrowth",
    "head": "clip_head",
    "drift": "clip_drift",
    "aesthetic": "laion_aesthetic",
    "motion": "farneback_flow",
    "peak_motion": "farneback_flow",
    "sharpness": "laplacian_sharpness",
    "grow": "subject_track",
    "shrink": "subject_track",
}


def _kind(rel: str) -> str | None:
    """What a project file is, by where it lives (None = not stored: builds, clip copies, logs)."""
    parts = rel.split("/")
    name = parts[-1]
    if parts[0] in ("build", "clips") or name.endswith((".log", ".json", ".txt", ".jsonl", ".bak", ".sh")):
        return None
    if name.endswith(".mp4"):
        if parts[0] == "takes":
            return "take"
        return "render" if name in ("short.mp4", "short-animated.mp4") else "old_render"
    if name.endswith((".wav", ".mp3")):
        return "audio"
    if name.endswith((".png", ".jpg")):
        if parts[0] == "shots" and len(parts) == 2 and name[:2].isdigit() and len(name) == 6:
            return "still"
        if parts[0] == "edits" and name.endswith(("-original.png", "-edited.png")):
            return "still_edit"
        return "try"  # unpicked tries, older still versions, rejected alternatives
    return None


def _object_key(project: str, rel: str, kind: str) -> str:
    stem = rel.rsplit(".", 1)[0]
    if kind in ("still", "still_edit", "try"):
        return f"raw/{project}/{stem}.webp"
    if kind in ("render", "old_render"):
        return f"processed/{project}/render/{rel}"
    return f"raw/{project}/{rel}"


History = dict[int, list[tuple[str, str]]]  # shot -> [(time, motion prompt text)], from git


def scan_media(project: Path, existing: dict[str, Row], codec: MediaCodec, prompts: History | None = None) -> list[Row]:
    """One bronze row per stored file of a project; live/stored flags carry over from the current bronze row."""
    takes = latest(_events(project))
    keep = {t["clip"] for t in takes.values() if t.get("label") or t.get("picked")}
    stills = _still_candidates(project)
    rows = []
    for path in sorted(p for p in project.rglob("*") if p.is_file()):
        rel = path.relative_to(project).as_posix()
        kind = _kind(rel)
        if not kind:
            continue
        media_id = f"{project.name}/{rel}"
        old = existing.get(media_id, {})
        checksum = codec.sha256(path)  # about 1 GB/s, so hashing every file each run is cheap and always right
        rows.append(
            {
                "media_id": media_id,
                "layer": "raw" if kind not in ("render", "old_render") else "processed",
                "parent_media_id": None,
                "type": "video" if path.suffix == ".mp4" else "audio" if kind == "audio" else "image",
                "project_id": project.name,
                "kind": kind,
                "shot": _shot(rel),
                "checksum": checksum,
                "bytes": path.stat().st_size,
                "object_key": _object_key(project.name, rel, kind),
                "object_bytes": old.get("object_bytes") if old.get("checksum") == checksum else None,
                "pinned": kind in ("still", "still_edit", "render", "audio") or str(path) in keep,
                "live": old.get("live", True),
                "stored": old.get("stored", False) and old.get("checksum") == checksum,
                "live_reason": old.get("live_reason"),
                **(
                    _lineage(project, path, takes, stills, old, checksum, codec, prompts or {})
                    if kind == "take"
                    else {}
                ),
            }
        )
    return rows


def _still_candidates(project: Path) -> list[tuple[str, bytes]]:
    """Every still a take may have started from (current, timestamped backups, edits), with its bytes."""
    paths = sorted({*project.glob("shots/*.png"), *project.glob("edits/*.png")})
    return [(f"{project.name}/{p.relative_to(project).as_posix()}", p.read_bytes()) for p in paths]


LINEAGE = ("seed", "frames", "take_key", "prompt_id", "prompt_version", "still_media_id", "prompt_source")


def _lineage(
    project: Path,
    path: Path,
    takes: dict[str, Row],
    stills: list[tuple[str, bytes]],
    old: Row,
    checksum: str,
    codec: MediaCodec,
    prompts: History,
) -> Row:
    """What made a take: seed, frames, key, the exact prompt version, and the still whose bytes match its key.

    Takes made before 2026-12-09 did not record their prompt. The take key is sha1(prompt, still bytes, frames), so the
    prompt is recovered by trying every committed wording of that shot (git history of animate.json) against every
    still candidate. A match is exact, never a guess. Found once, it is kept in bronze and not searched again.
    """
    if old.get("checksum") == checksum and old.get("prompt_source"):
        return {k: old.get(k) for k in LINEAGE}
    take = takes.get(str(path)) or {}
    key = take.get("key") or path.stem.split("-")[0]
    shot = _shot(path.relative_to(project).as_posix()) or 0
    frames = int(take.get("frames") or 0) or codec.frame_count(path)
    texts = [take["prompt"]] if take.get("prompt") else [t for _, t in prompts.get(shot, [])]
    found = next(
        (
            (text, sid)
            for text in texts
            for sid, data in stills
            if f"/{shot:02d}" in sid and take_key(text, data, frames) == key
        ),
        None,
    )
    text = found[0] if found else take.get("prompt")
    inferred = None
    if not text and prompts.get(shot):  # legacy take (no key): the wording committed when the file was made
        st = path.stat()  # birth time is macOS/BSD only; on Linux fall back to the modification time
        made = datetime.fromtimestamp(min(getattr(st, "st_birthtime", st.st_mtime), st.st_mtime)).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        earlier = [t for when, t in prompts[shot] if when <= made]
        inferred = earlier[-1] if earlier else prompts[shot][0][1]
        text = inferred
    seed = take.get("seed") or (path.stem.rsplit("seed", 1)[-1] if "seed" in path.stem else None)
    return {
        "seed": int(seed) if seed and str(seed).isdigit() else None,
        "frames": frames,
        "take_key": key,
        "prompt_id": f"motion/{project.name}/{shot:02d}",
        "prompt_version": version(text) if text else None,
        "still_media_id": found[1] if found else None,
        "prompt_source": "recorded"
        if take.get("prompt")
        else "recovered from git (exact key match)"
        if found
        else "inferred from file time (legacy take, not exact)"
        if inferred
        else "unknown",
    }


def _shot(rel: str) -> int | None:
    for part in rel.split("/"):
        if part[:2].isdigit():
            return int(part[:2])
    return None


def _events(project: Path) -> list[Row]:
    path = project / "takes" / "manifest.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line] if path.exists() else []


def store(media: list[Row], projects_root: Path, lake: Lake, codec: MediaCodec, work: Path) -> int:
    """Convert and store every live file not yet stored. Returns how many were stored."""
    count = 0
    for m in media:
        if not m["live"] or m["stored"]:
            continue
        src = projects_root / m["media_id"]
        if not src.exists():  # a processed file is made by its own step
            continue
        out = src
        if m["kind"] in ("still", "still_edit", "try"):
            out = codec.to_webp(src, work / m["object_key"], lossless=m["kind"] != "try")
        elif m["kind"] in ("render", "old_render"):
            out = codec.video_archive(src, work / m["object_key"])
        lake.put_file(out, m["object_key"])
        m["object_bytes"], m["stored"] = out.stat().st_size, True
        count += 1
    return count


def sheets(media: list[Row], projects_root: Path, lake: Lake, codec: MediaCodec, version: str, work: Path) -> list[Row]:
    """Processed contact sheets (still + 6 frames, first/last) for every live take: one asset each."""
    have = {m["media_id"]: m for m in media}
    out = []
    for take in [m for m in media if m["kind"] == "take" and m["live"]]:
        stem = take["media_id"].rsplit(".", 1)[0]
        project, rel = take["media_id"].split("/", 1)
        for part in ("sheet", "ends"):
            media_id = f"{stem}.{part}.{version}.webp"
            row = have.get(media_id) or {
                "media_id": media_id,
                "layer": "processed",
                "parent_media_id": take["media_id"],
                "type": "image",
                "project_id": project,
                "kind": part,
                "shot": take["shot"],
                "checksum": "",
                "bytes": 0,
                "object_key": f"processed/{project}/{part}/{rel.rsplit('.', 1)[0]}.{version}.webp",
                "object_bytes": None,
                "pinned": False,
                "live": True,
                "stored": False,
                "live_reason": None,
            }
            out.append(row)
        if all(have.get(f"{stem}.{p}.{version}.webp", {}).get("stored") for p in ("sheet", "ends")):
            continue
        clip = projects_root / take["media_id"]
        still = projects_root / project / "shots" / f"{take['shot']:02d}.png"
        if not still.exists():
            continue
        sheet, ends = codec.contact_sheet(clip, still, work / "sheets" / stem)
        for row, png in zip(out[-2:], (sheet, ends), strict=True):
            webp = codec.to_webp(png, work / row["object_key"], lossless=False)
            lake.put_file(webp, row["object_key"])
            row |= {"checksum": codec.sha256(webp), "bytes": webp.stat().st_size, "object_bytes": webp.stat().st_size}
            row["stored"] = True
    return out


def _jsonl(path: Path) -> list[Row]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def eval_tables(repo: Path, projects: list[Path]) -> dict[str, list[Row]]:
    """The trace store and the still-level evals, as bronze tables (nested values kept as JSON text):
    brz_trace (every model call: prompt, images, answer), brz_still_label (owner still labels), brz_still_verdict
    (still judge verdicts by image sha + judge version), brz_era (each era dossier entry with its sources)."""
    traces = [
        {**{k: t.get(k) for k in ("trace_id", "ts", "kind", "model", "prompt_sha", "prompt", "ok", "seconds")},
         "images": json.dumps(t.get("images", [])), "answer": json.dumps(t.get("answer"), default=str),
         "error": t.get("error")}
        for t in _jsonl(repo / "logs" / "traces.jsonl")
    ]  # fmt: skip
    labels, verdicts, era = [], [], []
    for p in projects:
        keys = ("shot", "sha", "category", "note", "by", "ts", "line")
        labels += [{"project_id": p.name, **{k: e.get(k) for k in keys}}
                   for e in _jsonl(p / "still_labels.jsonl") if e.get("sha")]  # fmt: skip
        cache = p / "still_verdicts.json"
        for key, v in (json.loads(cache.read_text()) if cache.exists() else {}).items():
            sha, version, *rest = key.split("|")
            verdicts.append({"project_id": p.name, "sha": sha, "judge_version": version, "labelled": bool(rest),
                             "shot": v.get("shot"), "passed": v.get("passed"),
                             "categories": json.dumps(v.get("categories", [])),
                             "reasons": v.get("reasons")})  # fmt: skip
        dossier = json.loads((p / "era.json").read_text()) if (p / "era.json").exists() else {}
        for section in ("events", "characters", "places", "dress", "mood", "world", "myths"):
            for n, item in enumerate(dossier.get(section) or []):
                name = item.get("id") or item.get("name") or item.get("who") or item.get("claim") or str(n)
                era.append({"project_id": p.name, "section": section, "entry": str(name)[:200],
                            "sources": json.dumps(item.get("sources", [])), "body": json.dumps(item)})  # fmt: skip
    return {"brz_trace": traces, "brz_still_label": labels, "brz_still_verdict": verdicts, "brz_era": era}


def label_history(projects: list[Path]) -> list[Row]:
    """brz_label replayed from the manifests in time order, so corrections show as closed rows."""
    table: list[Row] = []
    events = sorted(
        ((e.get("ts", ""), p, e) for p in projects for e in _events(p) if e["event"] == "label"), key=lambda x: x[0]
    )
    for ts, project, e in events:
        row = {
            "media_id": f"{project.name}/{Path(e['clip']).relative_to(project).as_posix()}",
            "category": e["category"],
            "note": e.get("note", ""),
            "by": e.get("by", ""),
            "status": "confirmed" if e.get("by") == "human" else "pending",
        }
        table = scd2(table, [row], MEDIA_KEY, ts or "1970-01-01")
    return table


def media_features(project: Path, groups: dict[str, Row], labels: dict[str, Row]) -> list[Row]:
    """feat_media rows for every take: scores, the gate verdict (recomputed now), the judge verdict, the review."""
    rows: list[Row] = []
    for clip, t in latest(_events(project)).items():
        if not Path(clip).exists():
            continue
        entity = f"{project.name}/{Path(clip).relative_to(project).as_posix()}"

        def add(group: str, name: str, num: float | None, text: str | None, ver: str, entity: str = entity) -> None:
            rows.append(
                {
                    "entity_id": entity,
                    "feature_group": group,
                    "feature_name": name,
                    "value_num": num,
                    "value_text": text,
                    "group_version": ver,
                }
            )

        scores = t.get("scores") or {}
        for name, value in scores.items():
            add(SCORE_GROUP.get(name, "unknown"), name, float(value), None, "unrecorded")  # scores predate the registry
        if scores:
            found = problems(ClipScore(**{k: scores.get(k, 1.0) for k in ClipScore.__dataclass_fields__}))
            ver = groups["gate_rules"]["group_version"]
            add("gate_rules", "passed", float(not found), None, ver)
            add("gate_rules", "problems", None, json.dumps(found), ver)
        if judge := t.get("judge"):
            ver = judge.get("version") or "v1"
            add("claude_judge", "passed", float(judge["passed"]), None, ver)
            add("claude_judge", "categories", None, json.dumps(judge.get("categories", [])), ver)
            add("claude_judge", "reasons", None, judge.get("reasons", ""), ver)
        if label := labels.get(entity):
            for name in ("category", "note", "status", "by"):
                add("review", name if name != "category" else "label", None, label[name], "human")
    return rows


def shot_features(project: Path, labels: dict[str, Row]) -> list[Row]:
    animate = project / "animate.json"
    spec = {int(k): v for k, v in json.loads(animate.read_text()).items()} if animate.exists() else {}
    narration = (project / "narration.txt").read_text() if (project / "narration.txt").exists() else ""
    lines = split_sentences(narration)
    rules = (project / "judge.txt").read_text().strip() if (project / "judge.txt").exists() else ""
    takes = latest(_events(project))
    overrides_file = project / "clips" / "overrides.json"
    overrides = json.loads(overrides_file.read_text()) if overrides_file.exists() else {}
    rows = []
    for shot, s in sorted(spec.items()):
        s = s if isinstance(s, dict) else {"prompt": s}  # a plain string is a prompt without checks
        mine = [t for t in takes.values() if t.get("shot") == shot]
        history = []
        for t in mine:
            entity = f"{project.name}/{Path(t['clip']).relative_to(project).as_posix()}"
            label = labels.get(entity, {})
            history.append(
                {
                    "problems": t.get("problems"),
                    "judge_categories": (t.get("judge") or {}).get("categories"),
                    "by": label.get("by"),
                    "note": label.get("note"),
                }
            )
        picked = [t["clip"] for t in mine if t.get("picked")]
        line = lines[shot - 1] if 0 < shot <= len(lines) else ""
        final, picked_by = _in_short(project, shot, mine)
        rows.append(
            {
                "shot_id": f"{project.name}/{shot:02d}",
                "project_id": project.name,
                "shot": shot,
                "line": line,
                "prompt_id": f"motion/{project.name}/{shot:02d}",
                "checks": s.get("checks", []),
                "tags": shot_tags(line, s.get("prompt", ""), " ".join(s.get("checks", []))),
                "rules": rules,
                "picked_entity_id": f"{project.name}/{Path(picked[-1]).relative_to(project).as_posix()}"
                if picked
                else None,
                "summary": shot_summary(history),
                "final_entity_id": f"{project.name}/{Path(final).relative_to(project).as_posix()}" if final else None,
                "picked_by": picked_by,
                "pick_note": overrides.get(str(shot)) or overrides.get(f"{shot:02d}"),
            }
        )
    return rows


def _in_short(project: Path, shot: int, takes: list[Row]) -> tuple[str | None, str | None]:
    """The take whose bytes are clips/NN.mp4 (what the render uses), and who picked it. A clip copied in by hand
    without a pick event is 'unrecorded'; no clip means the render uses the still."""
    clip = project / "clips" / f"{shot:02d}.mp4"
    if not clip.exists():
        return None, "still"
    want = hashlib.sha256(clip.read_bytes()).hexdigest()
    for t in takes:
        path = Path(t["clip"])
        same_size = path.exists() and path.stat().st_size == clip.stat().st_size
        if same_size and hashlib.sha256(path.read_bytes()).hexdigest() == want:
            return t["clip"], t.get("picked_by", "job") if t.get("picked") else "unrecorded"
    return None, "unknown clip"


def prompt_rows(templates: list[Path], lessons: list[Row]) -> list[Row]:
    """Templates and lessons (motion prompts come from motion_history)."""
    rows = [
        {
            "prompt_id": f"template/{p.stem}",
            "kind": "template",
            "text": p.read_text(),
            "author": "human",
            "tags": [],
            "roles": [p.stem],
            "severity_rule": None,
            "status": "active",
        }
        for p in templates
    ]
    for lesson in lessons:
        rows.append(
            {
                "prompt_id": f"lesson/{lesson['id']}",
                "kind": "lesson",
                "text": lesson["rule"],
                "author": lesson.get("author", "human"),
                "tags": lesson.get("tags", []),
                "roles": lesson.get("roles", []),
                "severity_rule": lesson.get("severity_rule"),
                "status": lesson.get("status", "active"),
            }
        )
    return [{**r, "prompt_version": version(r["text"])} for r in rows]


def motion_history(
    projects: list[Path], existing: list[Row], now: str, git: dict[str, History] | None = None
) -> list[Row]:
    """Every motion prompt text ever used, as SCD2 versions of motion/<project>/<NN>, rebuilt from the takes.

    A version starts when its first take was written (file time). The prompt in animate.json comes last; if no take
    used it yet, it keeps the start time it was first seen with, else `now`.
    """
    seen_at = {(r["prompt_id"], r["prompt_version"]): r["valid_from"] for r in existing if r.get("kind") == "motion"}
    rows: list[Row] = []
    for project in projects:
        uses: dict[str, list[tuple[str, str]]] = {}
        for e in _events(project):
            clip = Path(e.get("clip", ""))
            if e["event"] == "take" and e.get("prompt") and clip.exists():
                started = datetime.fromtimestamp(clip.stat().st_mtime).strftime("%Y-%m-%dT%H:%M:%S")
                uses.setdefault(f"motion/{project.name}/{int(e['shot']):02d}", []).append((started, e["prompt"]))
        for shot_no, versions in (git or {}).get(project.name, {}).items():
            uses.setdefault(f"motion/{project.name}/{shot_no:02d}", []).extend(versions)  # committed wordings
        animate = project / "animate.json"
        spec = json.loads(animate.read_text()) if animate.exists() else {}
        for shot, s in spec.items():
            text = (s if isinstance(s, dict) else {"prompt": s}).get("prompt")
            pid = f"motion/{project.name}/{int(shot):02d}"
            first: dict[str, str] = {}
            for started, used in sorted(uses.get(pid, [])):
                first.setdefault(used, started)
            if text and text not in first:
                first[text] = seen_at.get((pid, version(text)), now)
            ordered = sorted(first.items(), key=lambda kv: kv[1])
            if text:  # the current prompt is the current version, whatever its first-use time
                ordered = [kv for kv in ordered if kv[0] != text] + [(text, first[text])]
            rows += history([(t, _motion_row(pid, used)) for used, t in ordered])
    return rows


def _motion_row(pid: str, text: str) -> Row:
    return {"prompt_id": pid, "kind": "motion", "text": text, "author": "thinker", "tags": [], "roles": ["wan"],
            "severity_rule": None, "status": "active", "prompt_version": version(text)}  # fmt: skip


def _replace(lake: Lake, table: str, rows: list[Row], key: tuple[str, ...], report: list[str]) -> None:
    new, changed = scd1(lake.read(table), rows, key)
    if changed:
        lake.write(table, new)
    report.append(f"{table}: {len(new)} rows{'' if changed else ' (unchanged)'}")


def _bronze(
    lake: Lake,
    table: str,
    incoming: list[Row],
    key: tuple[str, ...],
    now: str,
    report: list[str],
    close_missing: bool = False,
) -> list[Row]:
    old = lake.read(table)
    new = scd2(old, incoming, key, now, close_missing)
    if len(new) != len(old) or new != old:
        lake.write(table, new)
    report.append(f"{table}: {sum(r['is_current'] for r in new)} current, {len(new)} with history")
    return new


def build_lake(
    repo: Path,
    templates: list[Path],
    projects: list[Path],
    lake: Lake,
    codec: MediaCodec,
    groups: list[Row],
    lessons: list[Row],
    now: str,
    only: list[str] | None = None,
    prompt_history: dict[str, History] | None = None,
    embed: Callable[[list[dict[str, str]]], list[list[float]]] | None = None,
) -> list[str]:
    """only: scan just these projects' files (faster); the feature store is always rebuilt from every project."""
    report: list[str] = []
    work = Path(tempfile.mkdtemp(prefix="lake-"))
    existing = {r["media_id"]: r for r in current(lake.read("brz_media"))}
    lake.set_stored_bytes(stored_bytes(list(existing.values())))  # the free-tier guard counts from here
    root = projects[0].parent if projects else repo / "projects"

    # raw files -> bronze metadata (SCD2); store the bytes once
    media = [
        row
        for p in projects
        if not only or p.name in only
        for row in scan_media(p, existing, codec, (prompt_history or {}).get(p.name))
    ]
    stored = store(media, root, lake, codec, work)
    sheet_group = next(g for g in groups if g["feature_group"] == "contact_sheet")
    media += sheets(media, root, lake, codec, sheet_group["group_version"], work)
    lake.append(
        "raw_file",
        [
            {
                "path": m["media_id"],
                "kind": m["kind"],
                "checksum": m["checksum"],
                "bytes": m["bytes"],
                "ingested_at": now,
            }
            for m in media
            if m["media_id"] not in existing
        ],
    )
    brz_media = _bronze(lake, "brz_media", media, MEDIA_KEY, now, report)
    labels_table = label_history(projects)
    if labels_table != lake.read("brz_label"):
        lake.write("brz_label", labels_table)
    report.append(f"brz_label: {sum(r['is_current'] for r in labels_table)} current, {len(labels_table)} with history")
    for table, rows in eval_tables(repo, projects).items():
        if rows and json.dumps(rows, sort_keys=True, default=str) != json.dumps(
            lake.read(table), sort_keys=True, default=str
        ):
            lake.write(table, rows)
        report.append(f"{table}: {len(rows)} rows")
    old_prompts = lake.read("brz_prompt")
    texts = scd2(
        [r for r in old_prompts if r.get("kind") != "motion"],
        prompt_rows(templates, lessons),
        ("prompt_id",),
        now,
        True,
    )
    brz_prompt = texts + motion_history(projects, old_prompts, now, prompt_history)
    if json.dumps(brz_prompt, sort_keys=True, default=str) != json.dumps(old_prompts, sort_keys=True, default=str):
        lake.write("brz_prompt", brz_prompt)
    report.append(f"brz_prompt: {sum(r['is_current'] for r in brz_prompt)} current, {len(brz_prompt)} with history")
    brz_groups = _bronze(lake, "brz_feat_group", groups, ("feature_group",), now, report)

    # feature store (SCD1): current, live only
    live = [m for m in current(brz_media) if m["live"]]
    labels = {r["media_id"]: r for r in current(labels_table)}
    group_rows = current(brz_groups)
    _replace(lake, "feat_group", group_rows, ("feature_group",), report)
    exact_text = {(p["prompt_id"], p.get("prompt_version")): p["text"] for p in brz_prompt}  # every version ever used
    _replace(
        lake,
        "entity_media",
        [
            {
                "entity_id": m["media_id"],
                "type": m["type"],
                "uri": m["object_key"],
                "project_id": m["project_id"],
                "shot": m["shot"],
                "kind": m["kind"],
                "checksum": m["checksum"],
                "bytes": m["bytes"],
                **{k: m.get(k) for k in LINEAGE},
                "prompt_text": exact_text.get((m.get("prompt_id"), m.get("prompt_version"))),
            }
            for m in live
            if m["layer"] == "raw" and m["type"] in ("image", "video")
        ],
        ("entity_id",),
        report,
    )
    by_parent: dict[str, dict[str, str]] = {}
    for m in live:
        if m["kind"] in ("sheet", "ends") and m["stored"]:
            by_parent.setdefault(m["parent_media_id"], {})[m["kind"]] = m["object_key"]
    _replace(
        lake,
        "asset_sheet",
        [
            {
                "asset_id": f"{parent}#sheet",
                "entity_id": parent,
                "sheet_uri": d.get("sheet"),
                "ends_uri": d.get("ends"),
                "group_version": sheet_group["group_version"],
            }
            for parent, d in sorted(by_parent.items())
        ],
        ("asset_id",),
        report,
    )
    groups_by = {g["feature_group"]: g for g in group_rows}
    live_ids = {m["media_id"] for m in live}
    feats = [r for p in projects for r in media_features(p, groups_by, labels) if r["entity_id"] in live_ids]
    _replace(lake, "feat_media", feats, ("entity_id", "feature_group", "feature_name"), report)
    shots = [r for p in projects for r in shot_features(p, labels)]
    _replace(lake, "feat_shot", shots, ("shot_id",), report)
    prompts = [r for r in current(brz_prompt) if r["status"] == "active"]
    _replace(lake, "feat_prompt", prompts, ("prompt_id",), report)

    # Lance: text for BM25 + CLIP vectors for ANN, text and images in one space (docs/data-lake.md)
    search = [{"ref_id": p["prompt_id"], "ref_kind": p["kind"], "text": p["text"]} for p in prompts]
    search += [
        {"ref_id": k, "ref_kind": "label_note", "text": f"{v['category']}: {v['note']}"} for k, v in labels.items()
    ]
    search += [{"ref_id": s["shot_id"], "ref_kind": "narration", "text": s["line"]} for s in shots if s["line"]]
    for r in search:
        r["content_hash"] = version(r["text"])
    images = [m for m in live if m["stored"] and (m["kind"] in ("still", "still_edit") or m["kind"] == "sheet")]
    search += [
        {"ref_id": m["parent_media_id"] if m["kind"] == "sheet" else m["media_id"],
         "ref_kind": "contact_sheet" if m["kind"] == "sheet" else m["kind"], "text": None, "uri": m["object_key"],
         "content_hash": m["checksum"], "_media": m}
        for m in images
    ]  # fmt: skip
    old = {(r["ref_id"], r["ref_kind"], r["content_hash"]): r.get("embedding") for r in lake.search_rows()}
    todo = []
    for r in search:
        r["embedding"] = old.get((r["ref_id"], r["ref_kind"], r["content_hash"]))
        if r["embedding"] is None and embed is not None:
            todo.append(r)
    if todo and embed is not None:
        items = [
            {"image": str(lake.local_path(r["uri"], r["content_hash"]))} if r.get("uri") else {"text": r["text"]}
            for r in todo
        ]
        for r, vec in zip(todo, embed(items), strict=True):
            r["embedding"] = vec
    for r in search:
        r.pop("_media", None)
    current_rows = lake.search_rows()
    key = lambda r: (r["ref_id"], r["ref_kind"], r.get("content_hash"), r.get("embedding") is not None)  # noqa: E731
    if sorted(map(key, search)) != sorted(map(key, current_rows)):
        lake.index_search(search)
    embedded = sum(r["embedding"] is not None for r in search)
    report.append(f"feat_search (Lance): {len(search)} rows, {embedded} embedded ({len(todo)} new this run)")

    with_vec = [r for r in search if r.get("embedding") is not None]
    names = [r for r in with_vec if r["ref_kind"] in ("motion", "narration") and r.get("text")]
    if with_vec:
        old_map = lake.read("feat_embedding_map")
        same = {(r["ref_id"], r["ref_kind"]) for r in old_map} == {(r["ref_id"], r["ref_kind"]) for r in with_vec}
        rebuild = not same or old_map[0].get("group_version") != version(json.dumps(MAP_PARAMS, sort_keys=True))
        if rebuild:
            rows = build_map(with_vec, names)
            for r in rows:
                r["group_version"] = version(json.dumps(MAP_PARAMS, sort_keys=True))
            lake.write("feat_embedding_map", rows)
        report.append(f"feat_embedding_map: {len(with_vec)} points{'' if rebuild else ' (unchanged)'}")

    used = stored_bytes(current(brz_media))
    report.append(f"stored this run: {stored} files; bucket usage: {used / 1e6:.0f} MB of 10,000 MB")
    if used > WARN_BYTES:
        report.append("WARNING: over 8 GB, retire files: just lake --retire-tier 1 (then 2, 3)")
    return report


def retire_and_purge(lake: Lake, ids: list[str], reason: str, now: str) -> list[str]:
    """Mark ids (and their processed children) live=False in bronze, delete their bytes, record stored=False."""
    media = current(lake.read("brz_media"))
    media, refused = retire(media, ids, reason)
    for media_id in purge_plan(media):
        row = next(m for m in media if m["media_id"] == media_id)
        lake.delete_file(row["object_key"])
        row["stored"] = False
    report: list[str] = []
    _bronze(lake, "brz_media", media, MEDIA_KEY, now, report)
    if refused:
        report.append(f"refused (pinned): {', '.join(refused)}")
    return report
