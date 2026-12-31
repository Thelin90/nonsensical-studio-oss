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
from nonsensical_studio.ports import Lake, MediaCodec

Row = dict[str, Any]
History = dict[int, list[tuple[str, str]]]  # shot -> [(time, motion prompt text)], from git
Stills = list[tuple[str, bytes]]  # (media id, bytes) of every still a take may have started from
MEDIA_KEY = ("media_id",)
WARN_BYTES = 8 * 1024**3  # R2 free tier is 10 GB; warn at 8
SCORE_GROUP = {"regrowth": "red_regrowth", "head": "clip_head", "drift": "clip_drift", "aesthetic": "laion_aesthetic",
               "motion": "farneback_flow", "peak_motion": "farneback_flow", "sharpness": "laplacian_sharpness",
               "grow": "subject_track", "shrink": "subject_track"}  # fmt: skip
LINEAGE = ("seed", "frames", "take_key", "prompt_id", "prompt_version", "still_media_id", "prompt_source")
FEATURE = ("entity_id", "feature_group", "feature_name", "value_num", "value_text", "group_version")
PROMPT = ("prompt_id", "kind", "text", "author", "tags", "roles", "severity_rule", "status")
STILLS = ("still", "still_edit", "try")
RENDERS = ("render", "old_render")


def _entity(project: Path, clip: str | Path) -> str:
    return f"{project.name}/{Path(clip).relative_to(project).as_posix()}"


def _json(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else {}


def _text(path: Path) -> str:
    return path.read_text() if path.exists() else ""


def _jsonl(path: Path) -> list[Row]:
    return [json.loads(x) for x in _text(path).splitlines() if x.strip()]


def _events(project: Path) -> list[Row]:
    return _jsonl(project / "takes" / "manifest.jsonl")


def _stamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds).strftime("%Y-%m-%dT%H:%M:%S")


def _shot(rel: str) -> int | None:
    return next((int(part[:2]) for part in rel.split("/") if part[:2].isdigit()), None)


def _kind(rel: str) -> str | None:
    """What a project file is, by where it lives (None = not stored: builds, clip copies, logs)."""
    parts = rel.split("/")
    name = parts[-1]
    if parts[0] in ("build", "clips") or name.endswith((".log", ".json", ".txt", ".jsonl", ".bak", ".sh")):
        return None
    if name.endswith(".mp4"):
        renders = ("short.mp4", "short-animated.mp4")
        return "take" if parts[0] == "takes" else "render" if name in renders else "old_render"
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
    if kind in STILLS:
        return f"raw/{project}/{rel.rsplit('.', 1)[0]}.webp"
    return f"processed/{project}/render/{rel}" if kind in RENDERS else f"raw/{project}/{rel}"


def scan_media(project: Path, existing: dict[str, Row], codec: MediaCodec, prompts: History | None = None) -> list[Row]:
    """One bronze row per stored file of a project; live/stored flags carry over from the current bronze row."""
    takes = latest(_events(project))
    keep = {t["clip"] for t in takes.values() if t.get("label") or t.get("picked")}
    stills = [(_entity(project, p), p.read_bytes()) for p in sorted({*project.glob("shots/*.png"),
                                                                       *project.glob("edits/*.png")})]  # fmt: skip
    rows = []
    for path in sorted(p for p in project.rglob("*") if p.is_file()):
        rel = path.relative_to(project).as_posix()
        if not (kind := _kind(rel)):
            continue
        old = existing.get(f"{project.name}/{rel}", {})
        checksum = codec.sha256(path)  # about 1 GB/s, so hashing every file each run is cheap and always right
        same = old.get("checksum") == checksum
        rows.append({
            "media_id": f"{project.name}/{rel}", "layer": "processed" if kind in RENDERS else "raw",
            "parent_media_id": None,
            "type": "video" if path.suffix == ".mp4" else "audio" if kind == "audio" else "image",
            "project_id": project.name, "kind": kind, "shot": _shot(rel), "checksum": checksum,
            "bytes": path.stat().st_size, "object_key": _object_key(project.name, rel, kind),
            "object_bytes": old.get("object_bytes") if same else None,
            "pinned": kind in ("still", "still_edit", "render", "audio") or str(path) in keep,
            "live": old.get("live", True), "stored": old.get("stored", False) and same,
            "live_reason": old.get("live_reason"),
            **(_lineage(project, path, takes.get(str(path)) or {}, stills, old if same else {}, codec, prompts or {})
               if kind == "take" else {}),
        })  # fmt: skip
    return rows


def _lineage(
    project: Path, path: Path, take: Row, stills: Stills, old: Row, codec: MediaCodec, prompts: History
) -> Row:
    """What made a take: seed, frames, key, the exact prompt version, and the still whose bytes match its key.

    Takes made before 2026-12-09 did not record their prompt. The take key is sha1(prompt, still bytes, frames), so the
    prompt is recovered by trying every committed wording of that shot (git history of animate.json) against every
    still candidate (current, timestamped backups, edits). A match is exact, never a guess. Found once, it is kept in
    bronze (old: the bronze row of the same bytes) and not searched again.
    """
    if old.get("prompt_source"):
        return {k: old.get(k) for k in LINEAGE}
    key = take.get("key") or path.stem.split("-")[0]
    shot = _shot(path.relative_to(project).as_posix()) or 0
    frames = int(take.get("frames") or 0) or codec.frame_count(path)
    texts = [take["prompt"]] if take.get("prompt") else [t for _, t in prompts.get(shot, [])]
    found = next(((text, sid) for text in texts for sid, data in stills
                  if f"/{shot:02d}" in sid and take_key(text, data, frames) == key), None)  # fmt: skip
    text = found[0] if found else take.get("prompt")
    inferred = None
    if not text and prompts.get(shot):  # legacy take (no key): the wording committed when the file was made
        st = path.stat()  # birth time is macOS/BSD only; on Linux fall back to the modification time
        made = _stamp(min(getattr(st, "st_birthtime", st.st_mtime), st.st_mtime))
        earlier = [t for when, t in prompts[shot] if when <= made]
        text = inferred = earlier[-1] if earlier else prompts[shot][0][1]
    seed = take.get("seed") or (path.stem.rsplit("seed", 1)[-1] if "seed" in path.stem else None)
    return {
        "seed": int(seed) if seed and str(seed).isdigit() else None, "frames": frames, "take_key": key,
        "prompt_id": f"motion/{project.name}/{shot:02d}", "prompt_version": version(text) if text else None,
        "still_media_id": found[1] if found else None,
        "prompt_source": "recorded" if take.get("prompt") else "recovered from git (exact key match)" if found
        else "inferred from file time (legacy take, not exact)" if inferred else "unknown",
    }  # fmt: skip


def store(media: list[Row], projects_root: Path, lake: Lake, codec: MediaCodec, work: Path) -> int:
    """Convert and store every live file not yet stored. Returns how many were stored."""
    count = 0
    for m in media:
        src = projects_root / m["media_id"]
        if not m["live"] or m["stored"] or not src.exists():  # a processed file is made by its own step
            continue
        out = src
        if m["kind"] in STILLS:
            out = codec.to_webp(src, work / m["object_key"], lossless=m["kind"] != "try")
        elif m["kind"] in RENDERS:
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
        ids = [f"{stem}.{part}.{version}.webp" for part in ("sheet", "ends")]
        out += [have.get(media_id) or {
            "media_id": media_id, "layer": "processed", "parent_media_id": take["media_id"], "type": "image",
            "project_id": project, "kind": part, "shot": take["shot"], "checksum": "", "bytes": 0,
            "object_key": f"processed/{project}/{part}/{rel.rsplit('.', 1)[0]}.{version}.webp", "object_bytes": None,
            "pinned": False, "live": True, "stored": False, "live_reason": None,
        } for part, media_id in zip(("sheet", "ends"), ids, strict=True)]  # fmt: skip
        still = projects_root / project / "shots" / f"{take['shot']:02d}.png"
        if all(have.get(i, {}).get("stored") for i in ids) or not still.exists():
            continue
        pngs = codec.contact_sheet(projects_root / take["media_id"], still, work / "sheets" / stem)
        for row, png in zip(out[-2:], pngs, strict=True):
            webp = codec.to_webp(png, work / row["object_key"], lossless=False)
            lake.put_file(webp, row["object_key"])
            size = webp.stat().st_size
            row |= {"checksum": codec.sha256(webp), "bytes": size, "object_bytes": size, "stored": True}
    return out


def eval_tables(repo: Path, projects: list[Path], steps: list[Row] | None = None) -> dict[str, list[Row]]:
    """The trace store and the still-level evals, as bronze tables (nested values kept as JSON text):
    brz_trace (every model call: prompt, images, answer), brz_still_label (owner still labels), brz_still_verdict
    (still judge verdicts by image sha + judge version), brz_era (each era dossier entry with its sources),
    brz_trajectory_step (each agent step from machine.db with its state, action and rewards, joined to brz_trace by
    its trace ids)."""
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
        for key, v in _json(p / "still_verdicts.json").items():
            sha, judge, *rest = key.split("|")
            verdicts.append({"project_id": p.name, "sha": sha, "judge_version": judge, "labelled": bool(rest),
                             "shot": v.get("shot"), "passed": v.get("passed"),
                             "categories": json.dumps(v.get("categories", [])),
                             "reasons": v.get("reasons")})  # fmt: skip
        dossier = _json(p / "era.json")
        for section in ("events", "characters", "places", "dress", "mood", "world", "myths"):
            for n, item in enumerate(dossier.get(section) or []):
                name = item.get("id") or item.get("name") or item.get("who") or item.get("claim") or str(n)
                era.append({"project_id": p.name, "section": section, "entry": str(name)[:200],
                            "sources": json.dumps(item.get("sources", [])), "body": json.dumps(item)})  # fmt: skip
    nested = ("trace_ids", "models", "state", "decisions")
    trajectory = [s | {k: json.dumps(s.get(k)) for k in nested} for s in steps or []]
    return {"brz_trace": traces, "brz_still_label": labels, "brz_still_verdict": verdicts, "brz_era": era,
            "brz_trajectory_step": trajectory}  # fmt: skip


def label_history(projects: list[Path]) -> list[Row]:
    """brz_label replayed from the manifests in time order, so corrections show as closed rows."""
    table: list[Row] = []
    events = sorted(((e.get("ts", ""), p, e) for p in projects for e in _events(p) if e["event"] == "label"),
                    key=lambda x: x[0])  # fmt: skip
    for ts, project, e in events:
        row = {"media_id": _entity(project, e["clip"]), "category": e["category"], "note": e.get("note", ""),
               "by": e.get("by", ""), "status": "confirmed" if e.get("by") == "human" else "pending"}  # fmt: skip
        table = scd2(table, [row], MEDIA_KEY, ts or "1970-01-01")
    return table


def media_features(project: Path, groups: dict[str, Row], labels: dict[str, Row]) -> list[Row]:
    """feat_media rows for every take: scores, the gate verdict (recomputed now), the judge verdict, the review."""
    rows: list[Row] = []
    for clip, t in latest(_events(project)).items():
        if not Path(clip).exists():
            continue
        scores = t.get("scores") or {}  # scores predate the group registry
        feats: list[tuple[Any, ...]] = [
            (SCORE_GROUP.get(n, "unknown"), n, float(v), None, "unrecorded") for n, v in scores.items()
        ]
        if scores:
            found = problems(ClipScore(**{k: scores.get(k, 1.0) for k in ClipScore.__dataclass_fields__}))
            ver = groups["gate_rules"]["group_version"]
            feats += [("gate_rules", "passed", float(not found), None, ver),
                      ("gate_rules", "problems", None, json.dumps(found), ver)]  # fmt: skip
        if judge := t.get("judge"):
            ver = judge.get("version") or "v1"
            feats += [("claude_judge", "passed", float(judge["passed"]), None, ver),
                      ("claude_judge", "categories", None, json.dumps(judge.get("categories", [])), ver),
                      ("claude_judge", "reasons", None, judge.get("reasons", ""), ver)]  # fmt: skip
        entity = _entity(project, clip)
        if label := labels.get(entity):
            feats += [("review", "label" if n == "category" else n, None, label[n], "human")
                      for n in ("category", "note", "status", "by")]  # fmt: skip
        rows += [dict(zip(FEATURE, (entity, *f), strict=True)) for f in feats]
    return rows


def shot_features(project: Path, labels: dict[str, Row]) -> list[Row]:
    spec = {int(k): v for k, v in _json(project / "animate.json").items()}
    lines = split_sentences(_text(project / "narration.txt"))
    rules = _text(project / "judge.txt").strip()
    takes = latest(_events(project))
    overrides = _json(project / "clips" / "overrides.json")
    rows = []
    for shot, s in sorted(spec.items()):
        s = s if isinstance(s, dict) else {"prompt": s}  # a plain string is a prompt without checks
        mine = [t for t in takes.values() if t.get("shot") == shot]
        seen = [{"problems": t.get("problems"), "judge_categories": (t.get("judge") or {}).get("categories"),
                 "by": label.get("by"), "note": label.get("note")}
                for t in mine for label in [labels.get(_entity(project, t["clip"]), {})]]  # fmt: skip
        picked = [t["clip"] for t in mine if t.get("picked")]
        line = lines[shot - 1] if 0 < shot <= len(lines) else ""
        final, picked_by = _in_short(project, shot, mine)
        rows.append({
            "shot_id": f"{project.name}/{shot:02d}", "project_id": project.name, "shot": shot, "line": line,
            "prompt_id": f"motion/{project.name}/{shot:02d}", "checks": s.get("checks", []),
            "tags": shot_tags(line, s.get("prompt", ""), " ".join(s.get("checks", []))), "rules": rules,
            "picked_entity_id": _entity(project, picked[-1]) if picked else None, "summary": shot_summary(seen),
            "final_entity_id": _entity(project, final) if final else None, "picked_by": picked_by,
            "pick_note": overrides.get(str(shot)) or overrides.get(f"{shot:02d}"),
        })  # fmt: skip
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


def _prompt(*values: Any) -> Row:
    row = dict(zip(PROMPT, values, strict=True))
    return row | {"prompt_version": version(row["text"])}


def prompt_rows(templates: list[Path], lessons: list[Row]) -> list[Row]:
    """Templates and lessons (motion prompts come from motion_history)."""
    return [_prompt(f"template/{p.stem}", "template", p.read_text(), "human", [], [p.stem], None, "active")
            for p in templates] + [
        _prompt(f"lesson/{x['id']}", "lesson", x["rule"], x.get("author", "human"), x.get("tags", []),
                x.get("roles", []), x.get("severity_rule"), x.get("status", "active"))
        for x in lessons
    ]  # fmt: skip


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
                uses.setdefault(f"motion/{project.name}/{int(e['shot']):02d}", []).append(
                    (_stamp(clip.stat().st_mtime), e["prompt"])
                )
        for shot_no, versions in (git or {}).get(project.name, {}).items():
            uses.setdefault(f"motion/{project.name}/{shot_no:02d}", []).extend(versions)  # committed wordings
        for shot, s in _json(project / "animate.json").items():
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
            motion = [(t, _prompt(pid, "motion", used, "thinker", [], ["wan"], None, "active")) for used, t in ordered]
            rows += history(motion)
    return rows


def _same(a: list[Row], b: list[Row]) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def _counts(table: str, rows: list[Row]) -> str:
    return f"{table}: {sum(r['is_current'] for r in rows)} current, {len(rows)} with history"


def _replace(lake: Lake, table: str, rows: list[Row], key: tuple[str, ...], report: list[str]) -> None:
    new, changed = scd1(lake.read(table), rows, key)
    if changed:
        lake.write(table, new)
    report.append(f"{table}: {len(new)} rows{'' if changed else ' (unchanged)'}")


def _bronze(lake: Lake, table: str, rows: list[Row], key: tuple[str, ...], now: str, report: list[str]) -> list[Row]:
    old = lake.read(table)
    new = scd2(old, rows, key, now)
    if new != old:
        lake.write(table, new)
    report.append(_counts(table, new))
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
    queries: list[Row] | None = None,
    steps: list[Row] | None = None,
) -> list[str]:
    """only: scan just these projects' files (faster); the feature store is always rebuilt from every project."""
    report: list[str] = []
    work = Path(tempfile.mkdtemp(prefix="lake-"))
    existing = {r["media_id"]: r for r in current(lake.read("brz_media"))}
    lake.set_stored_bytes(stored_bytes(list(existing.values())))  # the free-tier guard counts from here
    root = projects[0].parent if projects else repo / "projects"

    # raw files -> bronze metadata (SCD2); store the bytes once
    media = [row for p in projects if not only or p.name in only
             for row in scan_media(p, existing, codec, (prompt_history or {}).get(p.name))]  # fmt: skip
    stored = store(media, root, lake, codec, work)
    sheet_version = next(g for g in groups if g["feature_group"] == "contact_sheet")["group_version"]
    media += sheets(media, root, lake, codec, sheet_version, work)
    lake.append("raw_file", [{"path": m["media_id"], "kind": m["kind"], "checksum": m["checksum"], "bytes": m["bytes"],
                              "ingested_at": now} for m in media if m["media_id"] not in existing])  # fmt: skip
    brz_media = _bronze(lake, "brz_media", media, MEDIA_KEY, now, report)
    labels_table = label_history(projects)
    if labels_table != lake.read("brz_label"):
        lake.write("brz_label", labels_table)
    report.append(_counts("brz_label", labels_table))
    for table, rows in eval_tables(repo, projects, steps or []).items():
        if rows and not _same(rows, lake.read(table)):
            lake.write(table, rows)
        report.append(f"{table}: {len(rows)} rows")
    old_prompts = lake.read("brz_prompt")
    texts = scd2([r for r in old_prompts if r.get("kind") != "motion"], prompt_rows(templates, lessons),
                 ("prompt_id",), now, True)  # fmt: skip
    brz_prompt = texts + motion_history(projects, old_prompts, now, prompt_history)
    if not _same(brz_prompt, old_prompts):
        lake.write("brz_prompt", brz_prompt)
    report.append(_counts("brz_prompt", brz_prompt))
    brz_groups = _bronze(lake, "brz_feat_group", groups, ("feature_group",), now, report)
    if queries:  # saved queries with history: an edit closes the old version
        _bronze(lake, "brz_query", queries, ("query_id",), now, report)

    # feature store (SCD1): current, live only
    live = [m for m in current(brz_media) if m["live"]]
    labels = {r["media_id"]: r for r in current(labels_table)}
    group_rows = current(brz_groups)
    _replace(lake, "feat_group", group_rows, ("feature_group",), report)
    exact_text = {(p["prompt_id"], p.get("prompt_version")): p["text"] for p in brz_prompt}  # every version ever used
    entities = [{"entity_id": m["media_id"], "type": m["type"], "uri": m["object_key"], "project_id": m["project_id"],
                 "shot": m["shot"], "kind": m["kind"], "checksum": m["checksum"], "bytes": m["bytes"],
                 **{k: m.get(k) for k in LINEAGE},
                 "prompt_text": exact_text.get((m.get("prompt_id"), m.get("prompt_version")))}
                for m in live if m["layer"] == "raw" and m["type"] in ("image", "video")]  # fmt: skip
    _replace(lake, "entity_media", entities, ("entity_id",), report)
    by_parent: dict[str, dict[str, str]] = {}
    for m in live:
        if m["kind"] in ("sheet", "ends") and m["stored"]:
            by_parent.setdefault(m["parent_media_id"], {})[m["kind"]] = m["object_key"]
    assets = [{"asset_id": f"{parent}#sheet", "entity_id": parent, "sheet_uri": d.get("sheet"),
               "ends_uri": d.get("ends"), "group_version": sheet_version}
              for parent, d in sorted(by_parent.items())]  # fmt: skip
    _replace(lake, "asset_sheet", assets, ("asset_id",), report)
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
    search += [{"ref_id": k, "ref_kind": "label_note", "text": f"{v['category']}: {v['note']}"}
               for k, v in labels.items()]  # fmt: skip
    search += [{"ref_id": s["shot_id"], "ref_kind": "narration", "text": s["line"]} for s in shots if s["line"]]
    for r in search:
        r["content_hash"] = version(r["text"])
    search += [
        {"ref_id": m["parent_media_id"] if m["kind"] == "sheet" else m["media_id"],
         "ref_kind": "contact_sheet" if m["kind"] == "sheet" else m["kind"], "text": None, "uri": m["object_key"],
         "content_hash": m["checksum"]}
        for m in live if m["stored"] and m["kind"] in ("still", "still_edit", "sheet")
    ]  # fmt: skip
    indexed = lake.search_rows()
    old = {(r["ref_id"], r["ref_kind"], r["content_hash"]): r.get("embedding") for r in indexed}
    for r in search:
        r["embedding"] = old.get((r["ref_id"], r["ref_kind"], r["content_hash"]))
    todo = [r for r in search if r["embedding"] is None] if embed else []
    if todo and embed:
        items = [{"image": str(lake.local_path(r["uri"], r["content_hash"]))} if r.get("uri") else {"text": r["text"]}
                 for r in todo]  # fmt: skip
        for r, vec in zip(todo, embed(items), strict=True):
            r["embedding"] = vec
    key = lambda r: (r["ref_id"], r["ref_kind"], r.get("content_hash"), r.get("embedding") is not None)  # noqa: E731
    if sorted(map(key, search)) != sorted(map(key, indexed)):
        lake.index_search(search)
    embedded = sum(r["embedding"] is not None for r in search)
    report.append(f"feat_search (Lance): {len(search)} rows, {embedded} embedded ({len(todo)} new this run)")

    with_vec = [r for r in search if r.get("embedding") is not None]
    if with_vec:
        params = version(json.dumps(MAP_PARAMS, sort_keys=True))
        old_map = lake.read("feat_embedding_map")
        rebuild = {(r["ref_id"], r["ref_kind"]) for r in old_map} != {(r["ref_id"], r["ref_kind"]) for r in with_vec}
        if rebuild or old_map[0].get("group_version") != params:
            names = [r for r in with_vec if r["ref_kind"] in ("motion", "narration") and r.get("text")]
            lake.write("feat_embedding_map", [r | {"group_version": params} for r in build_map(with_vec, names)])
            rebuild = True
        report.append(f"feat_embedding_map: {len(with_vec)} points{'' if rebuild else ' (unchanged)'}")

    used = stored_bytes(current(brz_media))
    report.append(f"stored this run: {stored} files; bucket usage: {used / 1e6:.0f} MB of 10,000 MB")
    if used > WARN_BYTES:
        report.append("WARNING: over 8 GB, retire files: just lake --retire-tier 1 (then 2, 3)")
    return report


def retire_and_purge(lake: Lake, ids: list[str], reason: str, now: str) -> list[str]:
    """Mark ids (and their processed children) live=False in bronze, delete their bytes, record stored=False."""
    media, refused = retire(current(lake.read("brz_media")), ids, reason)
    for media_id in purge_plan(media):
        row = next(m for m in media if m["media_id"] == media_id)
        lake.delete_file(row["object_key"])
        row["stored"] = False
    report: list[str] = []
    _bronze(lake, "brz_media", media, MEDIA_KEY, now, report)
    return report + ([f"refused (pinned): {', '.join(refused)}"] if refused else [])
