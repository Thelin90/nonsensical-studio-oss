"""Composition root: wires adapters into use cases. Run through the justfile."""

import argparse
import importlib.metadata
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.audio.chatterbox_voice import ChatterboxVoice
from nonsensical_studio.adapters.audio.whisper_transcriber import WhisperTranscriber
from nonsensical_studio.adapters.llm.judges import ask_shows, ask_traits, judge_notes
from nonsensical_studio.adapters.llm.llm import model as llm_model
from nonsensical_studio.adapters.llm.trace import file_sha, step_minutes, step_traces
from nonsensical_studio.adapters.project.contract_files import append_jsonl, read_era, read_jsonl, read_subject
from nonsensical_studio.adapters.project.fs_project import FsProject, animate_spec
from nonsensical_studio.adapters.project.timed import timed
from nonsensical_studio.adapters.render.ffmpeg_renderer import ffmpeg_render
from nonsensical_studio.adapters.render.ffprobe import duration
from nonsensical_studio.adapters.render.pillow_thumbnail import slab_thumbnail
from nonsensical_studio.adapters.research.google_trends import GoogleTrends
from nonsensical_studio.adapters.research.json_backlog import JsonBacklog
from nonsensical_studio.adapters.research.json_benchmarks import JsonBenchmarks
from nonsensical_studio.adapters.research.wikipedia_pageviews import WikipediaPageviews
from nonsensical_studio.adapters.stills.flux_mlx import FluxSchnell
from nonsensical_studio.application.audio.generate_music import generate_music
from nonsensical_studio.application.audio.generate_voice import generate_voice
from nonsensical_studio.application.render.make_thumbnail import make_thumbnail
from nonsensical_studio.application.render.plan_timeline import plan_timeline
from nonsensical_studio.application.render.render_video import render_video
from nonsensical_studio.application.research.refresh_benchmarks import benchmark_digest, refresh_benchmarks
from nonsensical_studio.application.research.research_topics import research_topics
from nonsensical_studio.application.stills.generate_shots import generate_shots
from nonsensical_studio.config import (
    ANIMATE_PROFILES,
    BANDIT,
    LOGS,
    MACHINE_DB,
    PROJECTS,
    QWEN_EDIT_MODEL,
    RESEARCH,
    ROOT,
    prompt_file,
    prompt_files,
)
from nonsensical_studio.domain.agent.continuity import EVENTS
from nonsensical_studio.domain.agent.policy import ShotState
from nonsensical_studio.domain.animation.coverage import still_shots
from nonsensical_studio.domain.animation.prompt_rules import ADVICE_ONLY, blocking, drop_risky_clauses, lint
from nonsensical_studio.domain.animation.takes import ASPECTS, CATEGORIES, caught, explicit, latest
from nonsensical_studio.domain.llm.context import judge_rules, role_rules
from nonsensical_studio.domain.render.captions import caption_overlaps
from nonsensical_studio.domain.render.mismatches import caption_mismatches
from nonsensical_studio.domain.render.shots import reorder_map
from nonsensical_studio.domain.render.transitions import frames_for, segment_seconds
from nonsensical_studio.domain.script.era import line_brief, problems, unhedged
from nonsensical_studio.domain.script.packaging import estimate_seconds, spoken
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.domain.stills.still_identity import DEFAULT_THRESHOLD, flagged
from nonsensical_studio.domain.stills.still_judge import eval_still_judge
from nonsensical_studio.domain.stills.subject import IDENTITY, LABELS, SAME, fit_bar, reference_shot, traits_text
from nonsensical_studio.ports import ClipJudge, ClipScorer, Lake

STAMP = "%Y%m%d-%H%M%S"  # file-name timestamps
SCORES = ROOT / "logs" / "judge_scores.jsonl"  # one line per eval run: is each judge version getting better?
OPPORTUNITIES = ROOT / "datasets" / "finetune_opportunities.jsonl"  # every disagreement with an owner label


def _now(fmt: str = "%Y-%m-%dT%H:%M:%S") -> str:
    return time.strftime(fmt)


def _json(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else {}


def _lines(repo: FsProject) -> list[str]:
    return split_sentences(repo.load_script().narration)


def _picked(repo: FsProject, shot: int) -> list[dict[str, Any]]:
    return [t for t in latest(repo.take_events()).values() if t.get("shot") == shot and t.get("picked")]


def _ref_png(repo: FsProject) -> Path | None:
    ref = repo.root / "refs" / "subject.png"
    return ref if ref.exists() else None


def _lessons() -> list[dict[str, Any]]:
    """knowledge/lessons.yaml, checked against its contract (models/llm/contracts.py)."""
    from nonsensical_studio.adapters.project.contract_files import read_yaml_rows
    from nonsensical_studio.models.llm.contracts import Lesson

    return read_yaml_rows(ROOT / "knowledge" / "lessons.yaml", Lesson)


def _project(name: str) -> FsProject:
    root = PROJECTS / name
    if not root.exists():
        sys.exit(f"no project {name!r} in {PROJECTS} (create it with: just new {name})")
    return FsProject(root)


def cmd_new(a: argparse.Namespace) -> None:
    FsProject.scaffold(PROJECTS / a.project)
    print(f"created {PROJECTS / a.project}: " + (_script(a.project) if a.write else "fill narration.txt, prompts.txt "
          "(one per sentence), hook.txt"))  # fmt: skip


def _voice(repo: FsProject) -> None:
    generate_voice(repo, timed(ChatterboxVoice(), "chatterbox"), timed(WhisperTranscriber(), "whisper"))


def _stills(repo: FsProject, hook_tries: int = 3, only: list[int] | None = None, tries: int = 2) -> list[str]:
    return generate_shots(repo, timed(FluxSchnell(), "flux-schnell"), hook_tries, only, tries)


def cmd_voice(a: argparse.Namespace) -> None:
    _voice(_project(a.project))
    print("voice and word timings done")


def _require_era(repo: FsProject) -> dict[str, Any]:
    """Pictures and plans need the era dossier first: no era.json, no pictures."""
    path = repo.root / "era.json"
    if not path.exists():
        sys.exit(f"no era dossier for {repo.root.name}: run `just era {repo.root.name}` first")
    era = read_era(path)
    for p in problems(era, len(_lines(repo))):
        print(f"era: {p}", file=sys.stderr)
    return era


def _dossier(topic: str, wikipedia: str = "", narration: list[str] | None = None) -> dict[str, Any]:
    """The era dossier from the Wikipedia and Wikidata pages on the topic (several minutes)."""
    from nonsensical_studio.adapters.llm.era import Era
    from nonsensical_studio.adapters.research.wikipedia_sources import fetch

    sources = fetch(wikipedia or topic)
    print(f"researching the era of {topic!r} from {len(sources)} Wikipedia/Wikidata pages (several minutes)")
    return Era(prompt_file("era.md")).research(topic, sources, narration or [])


def _gather(root: Path, name: str, real: bool | None, limit: int = 30) -> str:
    """Real pictures of a real subject from the open archives into refs/real/."""
    from nonsensical_studio.adapters.research.archives import download, search
    from nonsensical_studio.application.research.gather_references import gather_references
    from nonsensical_studio.config import REFERENCE_LICENCES

    return gather_references(root, name, real, search, download, REFERENCE_LICENCES, limit)


def cmd_gather(a: argparse.Namespace) -> None:
    traits = read_subject((root := _project(a.project).root) / "refs" / "subject.yaml")
    print(_gather(root, a.query or traits.get("name") or "", traits.get("real"), a.limit))


def cmd_era(a: argparse.Namespace) -> None:
    from nonsensical_studio.config import NARRATOR_WORDS_PER_SECOND as PACE

    repo = _project(a.project)
    path = repo.root / "era.json"
    narration = _lines(repo) if (repo.root / "narration.txt").exists() else []
    if a.lines:
        from nonsensical_studio.adapters.llm.era import link_lines

        path.write_text(json.dumps(read_era(path) | {"lines": link_lines(read_era(path), narration)}, indent=1))
    elif not a.check:
        if path.exists():
            shutil.copy(path, repo.root / f"era-{_now(STAMP)}.json")
        dossier = _dossier(a.topic or a.project.replace("-", " "), a.wikipedia, narration)
        path.write_text(json.dumps(dossier, indent=1))
    dossier = read_era(path)
    found = problems(dossier, len(narration)) + unhedged(dossier, narration)
    print("\n".join(f"era: {p}" for p in found) or f"era dossier ok: {path}")
    if narration:  # length and opening at the narrator's measured pace, before any voice is made
        print(f"script: about {estimate_seconds(' '.join(narration), PACE)} s in the narrator's voice")
        for w in spoken(narration, PACE):
            print(f"packaging: {w}", file=sys.stderr)
    if found and a.check:
        sys.exit(1)


def _judge_tries(repo: FsProject, shots: list[int], lines: list[str], era: dict[str, Any], judge: Any,
                 cache: Path) -> dict[int, Path]:  # fmt: skip
    """Judge each current try and the still of these shots, list them per shot, and return the best picture."""
    from concurrent.futures import ThreadPoolExecutor

    from nonsensical_studio.application.stills.judge_stills import judge_stills

    current = re.compile(r"^\d\d-\d+\.png$")  # NN-SEED.png; kept-aside tries carry a timestamp
    tries = [(n, p) for n in shots for p in sorted(repo.root.glob(f"tries/{n:02d}-*.png")) if current.match(p.name)]
    tries += [(n, repo.shot_path(n)) for n in shots if repo.shot_path(n).exists()]

    def one(t: tuple[int, Path]) -> tuple[tuple[int, Path], Any]:
        try:
            return t, judge_stills({t[0]: t[1]}, lines, era, judge, cache)
        except Exception as e:  # one failed call (limit, timeout, no JSON) skips that try; rerun to fill it in
            print(f"  could not judge {t[1].name}: {type(e).__name__}", file=sys.stderr)
            return t, None

    with ThreadPoolExecutor(4) as pool:  # each call writes the cache; collect first, then save once
        results = [r for r in pool.map(one, tries) if r[1] is not None]
    best: dict[int, Path] = {}
    for n in shots:
        rows = [(t[1], v[n][1]) for t, v in results if t[0] == n]
        rows.sort(key=lambda r: (not r[1].passed, len(r[1].categories), r[0].parent.name != "shots"))  # ties: still
        print(f"shot {n:02d}:")
        for path, v in rows:
            print(f"  {'PASS' if v.passed else 'fail'} {path.name}: {','.join(v.categories)}  {v.reasons[:220]}")
        if rows:
            best[n] = rows[0][0]
    return best


def _reference(repo: Any, value: str = "") -> Path:
    """The subject reference: a shot number, a project-relative file, else refs/subject.png, else shot 1."""
    if value.isdigit():
        return Path(repo.shot_path(int(value)))
    if value:
        return Path(value) if Path(value).is_absolute() else repo.root / value
    return _ref_png(repo) or Path(repo.shot_path(1))


def _anchors(repo: Any, traits: dict[str, Any]) -> list[Path]:
    """The owner's subject shots, frozen in refs/ on first use: a later edit of such a shot never moves the subject."""
    out = []
    for n in traits.get("subject_shots") or []:
        frozen, still = repo.root / "refs" / f"subject-shot-{int(n):02d}.png", Path(repo.shot_path(int(n)))
        if not frozen.exists() and still.exists():
            shutil.copy(still, frozen)
        out += [frozen] if frozen.exists() else []
    return out


def _subject_rules(repo: Any) -> str:
    """refs/subject.yaml (must / never traits) as judge rule lines; empty without the file."""
    return traits_text(read_subject(repo.root / "refs" / "subject.yaml"))


def _notes(repo: FsProject) -> str:
    return "\n".join(n for n in (judge_notes(repo.root), _subject_rules(repo)) if n)


def _still_judge(repo: Any) -> Any:
    """The still judge: prompts/still_judge.md, still-judge lessons and refs/subject.png when present."""
    from nonsensical_studio.adapters.llm.judges import StillJudge

    template = prompt_file("still_judge.md").read_text()
    return StillJudge(template, judge_rules(_lessons(), "still-judge"), _notes(repo), _ref_png(repo))


def cmd_judge_stills(a: argparse.Namespace) -> None:
    """Judge each still against its line and the era dossier; with --labels, score the judge on owner labels."""
    from nonsensical_studio.application.stills.judge_stills import judge_labelled, judge_stills
    from nonsensical_studio.application.stills.judge_stills import sha as still_sha

    repo = _project(a.project)
    era, lines, judge = _require_era(repo), _lines(repo), _still_judge(repo)
    stills = {int(p.stem): p for p in sorted(repo.root.glob("shots/[0-9][0-9].png"))}
    if a.shots:
        stills = {k: v for k, v in stills.items() if k in a.shots}
    labels = _still_labels(repo.root) if a.labels else []
    cache = repo.root / "still_verdicts.json"
    if a.tries:
        best = _judge_tries(repo, a.shots or sorted(stills), lines, era, judge, cache)
        good = {e["sha"] for e in _still_labels(repo.root) if e["category"] == "good"}
        for shot, path in sorted(best.items()) if a.pick else ():
            if path != repo.shot_path(shot) and still_sha(repo.shot_path(shot)) not in good:  # the owner's "good" stays
                _pick(repo, shot, path)
        return
    blocked = []
    for shot, (sha, v) in sorted(judge_stills(stills, lines, era, judge, cache).items()):
        if shot < 1000:
            print(f"still {shot:02d} ({sha}): {'ok' if v.passed else 'BLOCKED ' + ','.join(v.categories)}")
            if v.reasons:
                print(f"    {v.reasons[:400]}")
            blocked += [] if v.passed else [shot]
    by_sha = judge_labelled(labels, repo.root / "still_labels", era, judge, cache) if a.labels else {}
    report = eval_still_judge(labels, by_sha)
    if report["rows"]:
        print(
            f"owner labels: caught {report['caught']}/{report['faults']} faults, "
            f"false alarms {report['false_alarms']}/{report['goods']} good stills (judge {judge.version})"
        )
        for r in report["rows"]:
            print(f"  {'ok   ' if r['ok'] else 'MISS '} still {r['shot']:02d} {r['category']}: {r['note'][:70]}")
        misses = [
            {"id": r["sha"], "project": repo.root.name, "picture": f"still_labels/{r['sha']}.png",
             "line": r.get("line", ""), "owner": r["category"], "note": r.get("note", ""), "judge": r["judge"]}
            for r in report["rows"] if not r["ok"]
        ]  # fmt: skip
        _track("still", judge.version, {k: report[k] for k in ("caught", "faults", "false_alarms", "goods")}, misses)
    print(f"blocked stills {blocked}: fix them before animating" if blocked else "every still passed")


def cmd_models(a: argparse.Namespace) -> None:
    """Model weights in our S3 bucket: `store REPO_ID --licence L` copies the HF snapshot in, `list` shows them."""
    from collections import defaultdict

    lake = _lake()
    if a.action == "list":
        sizes: dict[tuple[str, str, str], int] = defaultdict(int)
        for r in lake.read("models"):
            sizes[(r["repo_id"], r["revision"][:10], r["licence"])] += int(r["bytes"])
        for (repo_id, rev, lic), n in sorted(sizes.items()):
            print(f"{repo_id}@{rev}  {n / 1e9:.1f} GB  {lic}")
        return
    from huggingface_hub import snapshot_download

    from nonsensical_studio.application.lake.store_models import store_model

    if getattr(lake, "remote", False) and not getattr(lake, "local_server", False):
        raise SystemExit("model weights go only to the local VersityGW bucket, never to a paid/free-tier cloud one")
    for repo_id in a.repo_ids:
        snapshot = Path(snapshot_download(repo_id, local_files_only=True))
        print("\n".join(store_model(lake, repo_id, snapshot.name, snapshot, a.licence)))


def cmd_shots(a: argparse.Namespace) -> None:
    _require_era(repo := _project(a.project))
    print("\n".join(_stills(repo, a.hook_tries, a.only, a.tries)) or "nothing to generate")


def cmd_edit(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.stills.qwen_edit import QwenImageEdit
    from nonsensical_studio.application.stills.edit_shots import edit_shots

    repo = _project(a.project)
    instruction = a.instruction or (repo.root / "edit_prompt.txt").read_text().strip()
    editor = timed(QwenImageEdit(steps=a.steps), "qwen-image-edit", f"{a.steps}step")
    refs = tuple(_reference(repo, r) for r in a.reference)
    print("\n".join(edit_shots(repo, editor, a.shots, instruction, a.seed, a.from_current, refs)))


def _missing_part(repo: FsProject) -> str:
    from nonsensical_studio.domain.animation.prompt_rules import missing_part

    return missing_part(judge_notes(repo.root))


def cmd_animate(a: argparse.Namespace) -> None:
    from nonsensical_studio.application.animation.animate_shots import animate_shots

    repo = _project(a.project)
    prompts = repo.animation_prompts()
    if missing := [s for s in a.shots if s not in prompts]:
        print(f"shots {missing}: no prompt in animate.json, skipped (they play as stills)", file=sys.stderr)
        a.shots = [s for s in a.shots if s in prompts]
        if not a.shots:
            return
    blocking = []
    for index in a.shots or sorted(prompts):
        for category, warning in lint(prompts.get(index, ""), _missing_part(repo)):
            print(f"shot {index:02d}: {warning}", file=sys.stderr)
            blocking += [] if category in ADVICE_ONLY else [index]
    if blocking and not a.force:
        raise SystemExit(f"prompt lint: risky prompts in shots {sorted(set(blocking))}; reword or pass --force")
    if not a.no_eval:  # every labelled take from every project (a new project has none: it would always be green)
        _eval(_labelled_projects(), judge=not a.no_judge)
    scorer, judge = _scorer(repo), None if a.no_judge else _judge(repo)
    animator, frames = _animator(a), _frames(repo)
    print(
        "\n".join(animate_shots(repo, animator, scorer, a.shots or None, a.candidates, frames, judge, a.profile or ""))
    )


def _frames(repo: FsProject) -> dict[int, int]:
    """Clip length per shot, from the narration timeline."""
    shots = plan_timeline(repo, duration).shots
    return {k: frames_for(s) for k, s in enumerate(segment_seconds([s.duration for s in shots]), start=1)}


def _animator(a: argparse.Namespace) -> Any:
    """Wan 2.2 with a named profile's settings (config.ANIMATE_PROFILES), or the explicit ones in `a`."""
    from nonsensical_studio.adapters.animation.wan_animator import WanAnimator

    if a.profile:  # a named profile sets the model and its settings
        p = ANIMATE_PROFILES[a.profile]
        a.steps, a.guidance, a.cache = int(str(p["steps"])), float(str(p["guidance"])), float(str(p["cache"]))
        a.width, a.height = int(str(p["width"])), int(str(p["height"]))
        model, fps, anchor = str(p["model"]), int(str(p.get("fps", 24))), float(str(p.get("anchor", 0)))
        anchor_mode, one_expert = str(p.get("anchor_mode", "frame")), bool(p.get("one_expert", False))
    else:
        model, fps, anchor, anchor_mode, one_expert = "base", 24, 0.0, "frame", False
    wan = WanAnimator(a.steps, a.width, a.height, a.guidance, a.cache, model, fps, anchor, anchor_mode, one_expert)
    return timed(wan, "wan2.2-ti2v-5b" if model == "base" else f"wan2.2-ti2v-5b-{model}", wan.tag)


def _scorer(repo: FsProject) -> ClipScorer:
    from nonsensical_studio.adapters.animation.clip_scorer import WorkerClipScorer

    subject_file = repo.root / "subject.txt"  # what to track for shape changes, e.g. "a white animal"
    subject = subject_file.read_text().strip() if subject_file.exists() else None
    return timed(WorkerClipScorer(subject, _ref_png(repo), _missing_part(repo)), "clip-scorer")


def _judge(repo: FsProject) -> ClipJudge:
    from nonsensical_studio.adapters.llm.judges import ClipJudge

    template = prompt_file("judge.md").read_text()
    return timed(ClipJudge(repo.work_dir() / "judge", _notes(repo), template, judge_rules(_lessons())), "judge")


def _eval(projects: list[FsProject], judge: bool = True) -> None:
    """Every labelled take must still be called right by today's gate + judge, or we stop before spending GPU."""
    from nonsensical_studio.application.animation.eval_gate import eval_gate, report
    from nonsensical_studio.domain.project.contract import checked
    from nonsensical_studio.models.lake.contracts import PreferencePair

    results, pairs = eval_gate(projects, _scorer, _judge if judge else lambda _: None)  # type: ignore[arg-type]
    text, green = report(results)
    print(text)
    out = ROOT / "docs" / "gate-results.md"
    out.write_text(f"# Gate + judge on every labelled take (`just eval-gate`)\n\n{text}\n")
    data = ROOT / "datasets" / "preference_pairs.jsonl"
    data.parent.mkdir(exist_ok=True)
    data.write_text("".join(json.dumps(p) + "\n" for p in checked(pairs, PreferencePair, str(data))))
    if judge:
        rows = [r for r in {r["clip"]: r for r in results}.values() if explicit(r)]
        faults, goods = [r for r in rows if r["label"] != "good"], [r for r in rows if r["label"] == "good"]
        score = {"caught": sum(map(caught, faults)), "faults": len(faults)}
        score |= {"false_alarms": sum(map(caught, goods)), "goods": len(goods)}
        version = next((r["judge"]["version"] for r in rows if r.get("judge")), "")
        misses = [
            {"id": r["clip"], "project": r["project"], "shot": r["shot"], "owner": r["label"],
             "problems": r.get("problems"), "judge": (r.get("judge") or {}).get("reasons", "")}
            for r in rows if caught(r) == (r["label"] == "good")
        ]  # fmt: skip
        _track("take", version, score, misses)
    if not green:
        raise SystemExit("eval-gate is red: a labelled take is called wrong (see docs/gate-results.md)")


def _track(kind: str, version: str, score: dict[str, int], misses: list[dict[str, Any]]) -> None:
    """Log the judge's score on owner labels and keep each new disagreement as a fine-tuning example."""
    from nonsensical_studio.models.lake.contracts import JudgeScore

    for r in [r for r in read_jsonl(SCORES, JudgeScore) if r["kind"] == kind][-3:]:
        print(f"  earlier {r['ts'][:10]} {r['version']}: caught {r['caught']}/{r['faults']}, "
              f"false alarms {r['false_alarms']}/{r['goods']}")  # fmt: skip
    ts = _now()
    seen = {(r["kind"], r["id"], r["version"]) for r in read_jsonl(OPPORTUNITIES, JudgeScore)}
    new = [{"ts": ts, "kind": kind, "version": version, **m} for m in misses if (kind, m["id"], version) not in seen]
    append_jsonl(SCORES, [{"ts": ts, "kind": kind, "version": version, **score}], JudgeScore)
    append_jsonl(OPPORTUNITIES, new, JudgeScore)
    print(f"  logged to {SCORES.name}; {len(new)} new fine-tuning opportunities in {OPPORTUNITIES.name}")


def _labelled_projects() -> list[FsProject]:
    return [_project(p.parent.parent.name) for p in sorted(PROJECTS.glob("*/takes/manifest.jsonl"))]


def cmd_eval_gate(a: argparse.Namespace) -> None:
    _eval([_project(n) for n in a.projects] if a.projects else _labelled_projects(), judge=not a.no_judge)


def _lake() -> Lake:
    """LAKE_URI from the environment or lake.env (s3://<bucket> on MinIO, R2 or S3), else the local lake/ folder."""
    from nonsensical_studio.adapters.lake.delta_lance_lake import DeltaLanceLake

    env = Path.home() / ".config" / "nonsensical-studio" / "lake.env"  # outside the repo, mode 600
    for line in env.read_text().splitlines() if env.exists() else []:
        key, eq, value = line.partition("=")
        if eq and key.strip() and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    return DeltaLanceLake(os.environ.get("LAKE_URI", str(ROOT / "lake")))


def cmd_lake(a: argparse.Namespace) -> None:
    """raw files -> bronze (SCD2) -> processed files -> feature store (SCD1). See docs/data-lake.md."""
    from nonsensical_studio.adapters.lake.feature_groups import opencv_version, registry
    from nonsensical_studio.application.lake.build_lake import build_lake, retire_and_purge

    lake, now = _lake(), _now()
    if a.retire:
        out: Any = retire_and_purge(lake, a.retire, a.reason, now)
    else:
        from nonsensical_studio.adapters.lake.clip_embedder import embed_batch
        from nonsensical_studio.adapters.lake.git_history import motion_prompt_versions
        from nonsensical_studio.adapters.lake.media_codec import FfmpegPillowCodec
        from nonsensical_studio.config import query_seeds
        from nonsensical_studio.domain.lake.catalog import parse_queries
        from nonsensical_studio.domain.llm.context import version

        lessons = _lessons()
        judge_lessons = [x["id"] for x in lessons if "judge" in x["roles"]]
        groups = registry(llm_model(), version(prompt_file("judge.md").read_text()), judge_lessons, opencv_version())
        projects = sorted(p for p in PROJECTS.iterdir() if p.is_dir())
        history = {p.name: motion_prompt_versions(ROOT, p.name) for p in projects}
        embed = None if a.no_embed else embed_batch
        queries = [q for by, p in query_seeds().items() for q in parse_queries(p.read_text(), by)]
        steps = [s for p in projects for s in _machine().trajectory(p.name)] if MACHINE_DB.exists() else []
        out = build_lake(ROOT, prompt_files(), projects, lake, FfmpegPillowCodec(), groups, lessons, now,
                         a.projects or None, history, embed, queries, steps)  # fmt: skip
    for line in out:
        print(line)
    # Arrow's thread pool can deadlock at interpreter exit after delta-rs and Lance ran (stuck at 0% CPU
    # in ThreadPool::Shutdown). Every write is committed by now, so leave directly.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def cmd_lake_ui(a: argparse.Namespace) -> None:
    """Explore the lake: catalog, SQL with BM25/ANN/hybrid search, media and an Inspector per row."""
    import uvicorn

    from nonsensical_studio.adapters.explorer.lake_explorer_api import create_app
    from nonsensical_studio.adapters.lake.clip_embedder import TextEmbedder
    from nonsensical_studio.adapters.lake.delta_lance_lake import DeltaLanceLake
    from nonsensical_studio.adapters.lake.duckdb_lake import DuckDbLake

    lake = _lake()
    assert isinstance(lake, DeltaLanceLake)
    engine = DuckDbLake(lake, embed=TextEmbedder())
    url = f"http://127.0.0.1:{a.port}"
    print(f"lake explorer on {url}  (Ctrl-C to stop)", flush=True)
    if not a.no_open:
        subprocess.Popen(["open", url])
    uvicorn.run(create_app(engine, PROJECTS, ROOT, MACHINE_DB), host=a.host, port=a.port, log_level="warning")


def _still_labels(root: Path) -> list[dict[str, Any]]:
    """Owner labels on stills, latest per picture; each keeps a copy in still_labels/<sha>.png."""
    path = root / "still_labels.jsonl"
    events = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return list({e["sha"]: e for e in events if e.get("sha")}.values())


def _identity_bar(root: Path, subject: str, anchors: list[Path], fallback: float) -> float:
    """The main character bar fitted on the owner's identity labels, each scored against its closest subject shot.
    Scores are cached in still_labels/identity.json by label sha and anchor sha."""
    import hashlib

    from nonsensical_studio.adapters.stills.still_identity import still_identity

    kept, cache_path = root / "still_labels", root / "still_labels" / "identity.json"
    labels = [e for e in _still_labels(root) if e["category"] in IDENTITY and (kept / f"{e['sha']}.png").exists()]
    cache, keys = _json(cache_path), [hashlib.sha1(a.read_bytes()).hexdigest()[:12] for a in anchors]
    for anchor, key in zip(anchors, keys, strict=True):
        if todo := [kept / f"{e['sha']}.png" for e in labels if f"{e['sha']}-{key}" not in cache]:
            cache |= {f"{p.stem}-{key}": v for p, v in still_identity(subject, anchor, todo).items()}
            cache_path.write_text(json.dumps(cache, indent=1) + "\n")
    best = [(v, IDENTITY[e["category"]]) for e in labels
            if (v := max((x for k in keys if (x := cache.get(f"{e['sha']}-{k}")) is not None), default=None))
            is not None]  # fmt: skip
    bar, why = fit_bar([v for v, s in best if s], [v for v, s in best if not s], fallback)
    print(f"identity bar {bar:.2f} {why}")
    return bar


def _rank_tries(repo: FsProject, subject: str, reference: Path) -> None:
    """Rank the current tries per shot by identity to the reference; pick with `just pick <topic> <shot> <seed>`."""
    from nonsensical_studio.adapters.stills.still_identity import still_identity

    tries = sorted(p for p in repo.root.glob("tries/[0-9][0-9]-[0-9]*0.png") if p.with_suffix(".prompt.txt").exists())
    scores = still_identity(subject, reference, tries)
    (repo.root / "tries" / "identity.json").write_text(json.dumps({p.name: v for p, v in scores.items()}, indent=1))
    by_shot: dict[str, list[tuple[float, str]]] = {}
    for path, v in scores.items():
        by_shot.setdefault(path.name[:2], []).append((v if v is not None else -1.0, path.name))
    for shot, ranked in sorted(by_shot.items()):
        print(f"  {shot}: " + "  ".join(f"{name} {score:.3f}" for score, name in sorted(ranked, reverse=True)))


def cmd_stills_check(a: argparse.Namespace) -> None:
    """Same subject in every still? Identity against the reference, threshold learned from owner labels."""
    import hashlib

    from nonsensical_studio.adapters.stills.still_identity import still_identity

    repo = _project(a.project)
    if a.label:
        shot, category, *note = a.label
        still = repo.shot_path(int(shot)) if not a.image else Path(a.image)
        sha = hashlib.sha1(still.read_bytes()).hexdigest()[:12]
        kept = repo.root / "still_labels" / f"{sha}.png"
        kept.parent.mkdir(exist_ok=True)
        shutil.copy(still, kept)
        lines = _lines(repo)
        line = lines[int(shot) - 1] if 0 < int(shot) <= len(lines) else ""
        event = {"shot": int(shot), "sha": sha, "category": category, "note": " ".join(note), "by": "human",
                 "line": line, "ts": _now()}  # fmt: skip
        with (repo.root / "still_labels.jsonl").open("a") as f:
            f.write(json.dumps(event) + "\n")
        print(f"still {int(shot):02d} labelled {category}")
        return
    subject = (repo.root / "subject.txt").read_text().strip()
    if a.tries:
        _rank_tries(repo, subject, _reference(repo, a.reference))
        return
    stills = sorted(repo.root.glob("shots/[0-9][0-9].png"))
    labels = [e for e in _still_labels(repo.root) if e["category"] in LABELS]  # the rest feed the still judge
    labelled = [repo.root / "still_labels" / f"{e['sha']}.png" for e in labels]
    reference = _reference(repo, a.reference)
    scores = still_identity(subject, reference, stills + labelled)
    identity = {int(p.stem): scores[p] for p in stills}
    (repo.root / "still_identity.json").write_text(json.dumps(identity, indent=1) + "\n")
    by_sha = {e["sha"]: scores[p] for e, p in zip(labels, labelled, strict=True)}
    scored = [(v, LABELS[e["category"]]) for e in labels if (v := by_sha[e["sha"]]) is not None]
    threshold, why = fit_bar([v for v, s in scored if s], [v for v, s in scored if not s], DEFAULT_THRESHOLD)
    print(f"threshold {threshold} {why}, against {reference.name}")
    for shot, v in sorted(identity.items()):
        print(f"  {shot:02d}  {v if v is not None else 'not found'}")
    for e in labels:
        v = by_sha[e["sha"]]
        ok = (v is None or v < threshold) != LABELS[e["category"]]
        print(f"  label still {e['shot']:02d} ({e['sha']}) {e['category']}: identity {v} -> {'ok' if ok else 'WRONG'}")
    bad, ref_arg = flagged(identity, threshold, reference_shot(a.reference)), a.reference or "refs/subject.png"
    edit = f"different subject in stills {bad}: edit them with `just edit {a.project} N --reference {ref_arg}`"
    print(edit if bad else "same subject in every still")


def cmd_learn(a: argparse.Namespace) -> None:
    """After a run: what the next run uses, fitted on the owner's labels."""
    repo = _project(a.project)
    traits = read_subject(repo.root / "refs" / "subject.yaml")
    subject = (repo.root / "subject.txt").read_text().strip()
    _identity_bar(repo.root, subject, _anchors(repo, traits), float(traits.get("same_threshold", SAME)))
    from nonsensical_studio.domain.agent.rl import terminal

    store = _machine()
    rewards = terminal(store.trajectory(a.project), _still_labels(repo.root), list(latest(repo.take_events()).values()))
    store.set_terminal(rewards)
    print(f"terminal rewards from your labels: {sum(r > 0 for r in rewards.values())} good, "
          f"{sum(r < 0 for r in rewards.values())} bad attempts")  # fmt: skip
    from nonsensical_studio.domain.agent.bandit import logged, replay

    store.save_evidence(a.project, replay(logged(store.trajectory(a.project))))  # the bandit learns the labels too


def cmd_review(a: argparse.Namespace) -> None:
    from nonsensical_studio.application.animation.label_take import label_take

    print(label_take(_project(a.project), a.note, a.category, duration, a.shot, a.keep))


def cmd_think(a: argparse.Namespace) -> None:
    """The thinker plans prompt, checks and still edits per shot -> shot_plans.json; --apply writes animate.json."""
    repo = _project(a.project)
    _require_era(repo)
    lines, prompts, thinker = _lines(repo), repo.animation_prompts(), _thinker(repo)
    out = repo.root / "shot_plans.json"
    plans, complaint = _json(out), " ".join(a.complaint) if a.complaint else ""
    for index in a.shots or range(1, len(lines) + 1):
        plan, risky = _plan(repo, thinker, index, lines[index - 1], prompts.get(index, ""), complaint)
        plans[str(index)] = plan
        out.write_text(json.dumps(plans, indent=1))
        print(f"shot {index:02d}: {json.dumps(plan, indent=1)}")
        if a.apply and risky:
            print(f"shot {index:02d}: still risky after re-planning, not applied (it plays as a still)")
        elif a.apply:
            _apply_plan(repo.root / "animate.json", index, plan)


def cmd_agent(a: argparse.Namespace) -> None:
    _agent(a)
    cmd_render(argparse.Namespace(project=a.project, animated=True, allow_stills=True))
    cmd_thumbnail(argparse.Namespace(project=a.project, lines=None))


def _agent(a: argparse.Namespace) -> list[int]:
    """Run each shot as an agent (tools chosen by the thinker, allowed by domain/agent/policy.py); the open shots."""
    from nonsensical_studio.adapters.animation.wan_animator import take_tags
    from nonsensical_studio.adapters.stills import still_identity as identity
    from nonsensical_studio.adapters.stills.edit_blend import blend_edit, remove_marks, still_sharpness
    from nonsensical_studio.adapters.stills.palette import match_palette, palette
    from nonsensical_studio.adapters.stills.qwen_edit import QwenImageEdit
    from nonsensical_studio.application.agent.run_agent import Tool, run_agent
    from nonsensical_studio.application.animation.animate_shots import animate_shots, known_score
    from nonsensical_studio.application.stills.edit_shots import edit_shots
    from nonsensical_studio.application.stills.judge_stills import judge_stills
    from nonsensical_studio.domain.agent.bandit import choose, option_reward, update
    from nonsensical_studio.domain.agent.rl import REWARD_VERSION, SEEDS, agent_state, bucket, ladder_fix, step_reward
    from nonsensical_studio.domain.animation.clip_quality import problems
    from nonsensical_studio.domain.animation.prompt_rules import drop_avoided
    from nonsensical_studio.domain.stills.edit_blend import quality_drifted
    from nonsensical_studio.domain.stills.style import REDRAW_SEEDS, REDRAWS, SUBJECT_EDITS, off_look, strategy
    from nonsensical_studio.domain.stills.subject import (
        OTHER,
        not_anchor,
        redraw_text,
        subject_edit,
        swap_text,
        trait_questions,
        trusted,
        wrong_traits,
    )
    from nonsensical_studio.domain.stills.verdicts import passes

    repo = _project(a.project)
    era, lines = _require_era(repo), _lines(repo)
    still_identity = timed(identity.still_identity, "still-identity")  # its minutes count as GPU minutes
    thinker, still_judge, scorer = _thinker(repo), _still_judge(repo), _scorer(repo)
    reference, traits = _reference(repo), _subject_rules(repo)
    subject = (repo.root / "subject.txt").read_text().strip()
    spec_traits = read_subject(repo.root / "refs" / "subject.yaml")
    threshold = float(spec_traits.get("identity_threshold", DEFAULT_THRESHOLD))
    questions = trait_questions(spec_traits)
    wrong_now: dict[int, list[str]] = {}
    if questions and reference.exists():
        questions = trusted(questions, ask_traits(reference, questions))
        print(f"trait questions the reference answers right: {len(questions)}")
    anchors = _anchors(repo, spec_traits)
    same_bar = _identity_bar(repo.root, subject, anchors, float(spec_traits.get("same_threshold", SAME)))
    crop = anchors[0].with_name(f"{anchors[0].stem}-crop.png") if anchors else reference
    if anchors and not crop.exists():
        still_identity(subject, anchors[0], [], crop)  # the animal alone: given the whole shot, a redraw kept its own
    reference = crop  # edits and redraws draw the animal from the anchor

    def subject_wrong(shot: int, still: Path) -> list[str]:
        """Wrong traits, then a subject that is not the anchor's individual, whatever the line tells. A subject shot
        is held to its own frozen copy, so a redraw of it keeps the approved animal."""
        wrong = wrong_traits(spec_traits, ask_traits(still, questions)) if questions else []
        if anchors:
            other = not_anchor([still_identity(subject, a, [still])[still] for a in anchors], same_bar)
            wrong += [other] if other else []
        return wrong

    look_shots = [p for s in spec_traits.get("style_shots") or [] if (p := repo.shot_path(int(s))).exists()]
    rules = sorted({r for n in range(1, len(lines) + 1) for r in line_brief(era, n)["never"]})
    untrusted = {r for p in look_shots for r in ask_shows(p, rules)}  # a rule the owner's look shots break misfires
    print(f"never-show rules the look shots pass: {len(rules) - len(untrusted)} of {len(rules)}")

    def era_wrong(shot: int, still: Path) -> list[str]:
        """The line's never-show rules the still breaks, such as a wrong uniform."""
        asked = [r for r in line_brief(era, shot)["never"] if r not in untrusted]
        return [f"shows {r}" for r in ask_shows(still, asked)]

    editor = timed(QwenImageEdit(steps=8), "qwen-image-edit", "8step")
    profile = argparse.Namespace(profile=a.profile, steps=40, width=704, height=1280, guidance=5.0, cache=0.0)
    animator, frames, spec = _animator(profile), _frames(repo), _json(repo.root / "animate.json")
    blending = spec_traits.get("blend_edits", True)
    looks, tags, look_tries, rungs = [palette(p) for p in look_shots], take_tags(), dict[int, int](), dict[int, str]()
    redraws, wrong_last, traits_now = dict[int, int](), dict[int, list[str]](), dict[int, list[str]]()  # last check
    before, decided = dict[int, dict[str, Any]](), dict[int, list[dict[str, Any]]]()  # the step's state and choices
    store = _machine()
    evidence, pending = store.evidence(a.project), dict[int, tuple[list[dict[str, Any]], Any]]()

    def pick(shot: int, decision: str, arms: list[str], ladder: str) -> str:
        """An option for the shot's step, logged with its context: the bandit's with BANDIT=1, else the ladder's."""
        d = {"decision": decision, "bucket": bucket(before[shot]), "arms": arms, "ladder": ladder}
        arm, p = choose(evidence, d, rng) if BANDIT else (ladder, 1.0)
        decided.setdefault(shot, []).append(d | {"arm": arm, "propensity": p})
        return arm

    def learn(shot: int, passed: bool) -> None:
        """A fix's option ends at the next still check: its choices are rewarded on whether the still passed."""
        chosen, gpu = pending.pop(shot)
        for d in chosen:
            evidence.update(update(evidence, d["decision"], d["bucket"], d["arm"], option_reward(passed, gpu)))
        store.save_evidence(a.project, evidence)

    def log(event: dict[str, Any]) -> None:
        print(f"shot {event['shot']:02d} {event['tool']}: {event['result'][:200]}")

    def origin(shot: int) -> Path:
        """The shot's still before the agent's first edit: every edit blends into this scene."""
        path, start = repo.edit_path(shot, "agent-origin"), repo.edit_path(shot, "agent-start")
        if not path.exists():
            shutil.copy(start if start.exists() else repo.shot_path(shot), path)
        return path

    def restore_scene(shot: int) -> str:
        """A still redrawn as a whole picture (an older edit, or by hand) gets its original scene back."""
        still, first = repo.shot_path(shot), origin(shot)
        if not blending or not quality_drifted(still_sharpness(first), still_sharpness(still)):
            return ""
        whole = repo.edit_path(shot, f"whole-{_now(STAMP)}")
        shutil.copy(still, whole)
        share = blend_edit(subject, first, still)
        if share > 0.5:  # most of the picture changed: a new still, which becomes the original
            shutil.copy(whole, still)
            shutil.copy(still, first)
            return "a new picture, kept as the original; "
        return f"scene restored from the original still ({share:.0%} kept from the edit); "

    def check_still(st: ShotState, _: str) -> str:
        if restored := restore_scene(st.shot):
            st.clip_ok = False  # the clip was made from the old still
        remove_marks(origin(st.shot), repo.edit_path(st.shot, "agent-origin-marked"))  # blends start from a clean scene
        if marks := remove_marks(repo.shot_path(st.shot), repo.edit_path(st.shot, f"marked-{_now(STAMP)}")):
            restored += f"{marks} stray mark(s) painted out; "
            st.clip_ok = False
        still = repo.shot_path(st.shot)
        _, v = judge_stills({st.shot: still}, lines, era, still_judge, repo.root / "still_verdicts.json")[st.shot]
        score = still_identity(subject, reference, [still])[still] if still != reference else 1.0
        wrong = subject_wrong(st.shot, still)
        seen = wrong_now.get(st.shot, [])  # edits restart from the run's still, so each one fixes every trait seen
        wrong_now[st.shot], traits_now[st.shot] = seen + [w for w in wrong if w not in seen], wrong
        # with traits, they decide the subject: the likeness score mostly sees colour (it passed a wrong subject)
        same = not wrong if questions or anchors else score is not None and score >= threshold
        # the owner reviewed this scene and kept parts: their eye outranks the judge's, until a redraw makes a new scene
        edits = repo.root / "edits"  # a redraw leaves redraw-*; before v0.6.3 the ladder left two look-before files
        n = f"{st.shot:02d}"
        redrew = any(edits.glob(f"{n}-redraw-*.png")) or len(list(edits.glob(f"{n}-look-before-*"))) > 1
        kept = bool(st.keep) and not redrew
        off = off_look(palette(still), looks) if looks and still not in look_shots else ""
        rungs[st.shot] = strategy(look_tries.get(st.shot, 0)) if off else ""  # every rung spent: reported only
        shown = era_wrong(st.shot, still)
        ok = passes(v, st.line, bool(questions)) and not shown
        found = [] if ok or kept else [re.sub(r"\[\d\] \w+: ", "", v.reasons)] + shown
        opened = [f["reason"] for f in store.findings(a.project) if f["shot"] == st.shot]  # the continuity judge's
        wrong_last[st.shot] = wrong + found + opened  # what edits failed to fix: escalate on it
        st.still_ok = (ok or kept) and same and not rungs[st.shot] and not opened
        subject_text = ("subject traits wrong: " + "; ".join(wrong)) if wrong else "subject traits ok"
        low = "" if questions or same else f" (below {threshold}: another-looking subject)"
        cont = "; continuity: " + "; ".join(opened) if opened else ""
        judged = (
            ("passes" if ok else ("reported only, owner kept this scene: " if kept else "fails: ") + v.reasons)
            + cont
            + ("; era: " + "; ".join(shown) if shown else "")
        )
        off = f"; look off ({off}): {rungs[st.shot] or 'every strategy tried, reported only'}" if off else ""
        return f"{restored}judge {judged}; {subject_text if questions else 'no traits'}; likeness {score}{low}{off}"

    def restyle(st: ShotState, rung: str) -> str:
        """The next rung of the look ladder: a redraw repaints the shot's own scene in a look shot's style."""
        n, still = look_tries.get(st.shot, 0) + 1, repo.shot_path(st.shot)
        look_tries[st.shot] = n
        shutil.copy(still, before := repo.edit_path(st.shot, f"look-before-{_now(STAMP)}"))
        if rung == "redraw":  # the seed with the fewest wrong traits, then showing the line, then on the look

            def fault(out: Path) -> tuple[int, int, bool]:
                _, v = judge_stills({st.shot: out}, lines, era, still_judge, repo.root / "still_verdicts.json")[st.shot]
                missed = (not passes(v, st.line, bool(questions))) + len(era_wrong(st.shot, out))
                return len(subject_wrong(st.shot, out)), missed, bool(off_look(palette(out), looks))

            scene, faults = repo.load_script().prompts[st.shot - 1], {before: fault(before)}  # never worse than now
            now = wrong_now.get(st.shot, [])
            seen = now + [w for w in wrong_last.get(st.shot, []) if w not in now]
            fix = thinker.polish(repo.shot_path(st.shot), scene, seen) if seen else ""  # findings as positive targets
            text = redraw_text(scene, st.line, spec_traits.get("must") or [], fix)
            if not (base := repo.edit_path(st.shot, "scene")).exists():  # the still before its first look rung, kept:
                shutil.copy(min(repo.root.glob(f"edits/{st.shot:02d}-look-before-*.png")), base)  # later stills drift
            for seed in range(n * 10, n * 10 + int(pick(st.shot, "seeds", list(SEEDS), str(REDRAW_SEEDS)))):
                out = repo.edit_path(st.shot, f"redraw-{seed}")
                editor.edit(base, text, seed, out, (look_shots[0], reference))
                match_palette(out, look_shots, out)
                faults[out] = fault(out)
                if faults[out] == (0, 0, False):
                    break
            shutil.copy(min(faults, key=faults.__getitem__), still)
            wrong_now.pop(st.shot, None)  # a new subject: its traits are asked again
        else:
            match_palette(still, look_shots, still)
        st.spent["edit_still"] = st.spent.get("edit_still", 0) - 1  # the ladder has its own limit
        for name in ("agent-origin", "agent-start"):  # the new look is the scene later edits start from
            shutil.copy(still, repo.edit_path(st.shot, name))
        st.still_ok, st.clip_ok = None, False
        best = f"best of {len(faults) - 1} redraws and the still before, " if rung == "redraw" else ""
        return f"look {rung} (try {n}): {best}colours matched"

    def swap(st: ShotState) -> str:
        """The main character painted in from the subject crop: the best seed by likeness to the subject shots."""
        redraws[st.shot] = n = redraws.get(st.shot, 0) + 1
        still, likeness = repo.shot_path(st.shot), dict[Path, float]()
        shutil.copy(still, repo.edit_path(st.shot, f"swap-before-{_now(STAMP)}"))
        for seed in range(n * 10, n * 10 + int(pick(st.shot, "seeds", list(SEEDS), str(REDRAW_SEEDS)))):
            out = repo.edit_path(st.shot, f"swap-{seed}")
            editor.edit(still, swap_text(spec_traits.get("must") or []), seed, out, (reference,))
            likeness[out] = max((x for a in anchors if (x := still_identity(subject, a, [out])[out])), default=0.0)
            if likeness[out] >= same_bar:
                break
        best = max(likeness, key=likeness.__getitem__)
        shutil.copy(best, still)
        for name in ("agent-origin", "agent-start", "scene"):  # later edits and redraws start from the swapped still
            shutil.copy(still, repo.edit_path(st.shot, name))
        st.spent["edit_still"] = st.spent.get("edit_still", 0) - 1  # the swap has its own limit
        wrong_now.pop(st.shot, None)
        st.still_ok, st.clip_ok = None, False
        return f"main character swapped in from the subject shot: best likeness {likeness[best]:.2f} of {len(likeness)}"

    def fault(shot: int) -> str:
        """What the last check found, the context of the next fix."""
        wrong = traits_now.get(shot, [])
        if any(w.startswith(OTHER) for w in wrong):
            return "other"
        return "look" if rungs.get(shot) else "traits" if wrong else "scene" if wrong_last.get(shot) else ""

    def edit_still(st: ShotState, instruction: str) -> str:
        other, rung = fault(st.shot) == "other", rungs.get(st.shot, "")
        swaps_left = redraws.get(st.shot, 0) < REDRAWS
        if other and anchors and not swaps_left:  # swaps spent, and a blend keeps 3-5% of a new animal: owner's call
            who = next(w for w in traits_now[st.shot] if w.startswith(OTHER))
            st.done = f"gave up: {who} after {redraws.get(st.shot, 0)} swaps"
            return st.done
        scene_fault = blending and not traits_now.get(st.shot)  # traits right: a blend keeps the scene, redraw at once
        stuck = bool(wrong_last.get(st.shot)) and (
            scene_fault or other or st.spent.get("edit_still", 0) >= SUBJECT_EDITS
        )
        arms = [arm for arm, ok in (("swap", anchors and other and swaps_left), ("match", rung == "match"),
                ("redraw", look_shots and (rung == "redraw" or swaps_left)), ("edit", True)) if ok]  # fmt: skip
        # the subject first (a look rung keeps the animal), then the look, then a redraw: a blend keeps the scene
        if (arm := pick(st.shot, "fix", arms, ladder_fix(arms, rung, stuck))) == "swap":
            return swap(st)
        if arm == rung:
            return restyle(st, rung)
        if arm == "redraw":
            redraws[st.shot] = redraws.get(st.shot, 0) + 1
            return restyle(st, "redraw")
        if fix_traits := traits_now.get(st.shot) and wrong_now[st.shot]:  # traits wrong now: fix all seen
            instruction = subject_edit(spec_traits, wrong_now[st.shot])
        keep = f" Keep unchanged: {'; '.join(st.keep)}." if st.keep else ""
        text = instruction + keep + " Picture 2 shows exactly how the subject must look."
        seed = st.spent.get("edit_still", 0) + 1
        start = repo.edit_path(st.shot, "agent-start")  # every edit starts from the run's still: stacked edits drift
        if seed == 1 or not start.exists():
            shutil.copy(repo.shot_path(st.shot), start)
        else:
            shutil.copy(start, repo.shot_path(st.shot))
        edit_shots(repo, editor, [st.shot], text, seed, True, (reference,))
        st.still_ok, st.clip_ok = None, False  # a new still: check it again, and its old clip no longer matches
        built = " with the subject edit built from the traits" if fix_traits else ""
        if scene_fault:  # a blend keeps ~84% of the old scene, so it never removed a wrong-era detail: keep the edit
            shutil.copy(repo.shot_path(st.shot), origin(st.shot))
        elif blending:  # a subject fix: the scene stays at its original still's quality
            shutil.copy(repo.shot_path(st.shot), repo.edit_path(st.shot, f"agent-edit{seed}-full"))
        share = blend_edit(subject, origin(st.shot), repo.shot_path(st.shot)) if blending and not scene_fault else None
        blended = f", blended into the original ({share:.0%} from the edit)" if share is not None else ""
        return f"edited (seed {seed}){built}{blended}; the original is kept in edits/"

    def plan_motion(st: ShotState, instruction: str) -> str:
        current = repo.animation_prompts().get(st.shot, "")
        keep = f" Keep unchanged: {'; '.join(st.keep)}." if st.keep else ""  # what the owner liked stays in the motion
        plan, risky = _plan(repo, thinker, st.shot, st.line, current, instruction + keep)
        if avoid := spec_traits.get("avoid_in_motion"):
            plan["prompt"] = drop_avoided(plan["prompt"], avoid)
        if risky:
            return f"plan still risky ({'; '.join(risky)}): not applied"
        _apply_plan(repo.root / "animate.json", st.shot, plan)
        st.planned, st.clip_ok = True, False
        return f"new prompt: {plan['prompt']}"

    def animate(st: ShotState, _: str) -> str:
        report = animate_shots(repo, animator, scorer, [st.shot], a.candidates, frames, None, a.profile,
                               st.motion_seed or 1)  # fmt: skip
        st.clip_ok = any("using seed" in r for r in report)
        return " | ".join(r.split(": ", 1)[-1] for r in report)

    def clip_ok(shot: int) -> bool:
        """The shot's picked clip passes today's gate, against today's still, and no owner label asks to fix it."""
        picked, clip = _picked(repo, shot), repo.clip_path(shot)
        if not picked or not clip.exists() or clip.stat().st_mtime < repo.shot_path(shot).stat().st_mtime:
            return False  # no clip, or the still changed after it: a cached score was against the old still
        if (take := picked[-1]).get("label") not in (None, "good"):
            return False
        if (tag := tags.get(str(take.get("clip")), "an older profile")) != animator.tag:  # one model across the Short
            print(f"shot {shot:02d}: its clip was made with {tag}, not {animator.tag}: animate it again")
            return False
        score = known_score(take) or scorer.score(clip, repo.shot_path(shot))
        return not problems(score, repo.animation_gates().get(shot))

    def decide(st: ShotState, tools: dict[str, str]) -> dict[str, Any]:
        n = st.shot
        before[n] = agent_state(st, fault=fault(n), swaps=redraws.get(n, 0), look_tries=look_tries.get(n, 0))
        return thinker.step(repo.shot_path(n), st, tools, traits)

    tools: dict[str, Tool] = {"check_still": check_still, "edit_still": edit_still, "plan_motion": plan_motion,
                              "animate": animate}  # fmt: skip
    open_shots, left = [], []
    models = {"thinker": llm_model(), "still_judge": still_judge.version, "editor": QWEN_EDIT_MODEL}
    run_id = store.open_run(a.project, importlib.metadata.version("nonsensical-studio"), models)
    rng = random.Random(run_id)  # a run's bandit draws replay from its id
    progress = store.progress(a.project)  # per open shot: budget spent, history, look tries, redraws
    for shot in a.shots or range(1, len(lines) + 1):
        entry = spec.get(str(shot))
        keep = entry.get("keep", []) if isinstance(entry, dict) else []
        prompt = repo.animation_prompts().get(shot, "")
        if risky := blocking(prompt, _missing_part(repo)) if prompt else []:  # a rule learned after the take was made
            print(f"shot {shot:02d}: its motion prompt trips a rule learned since ({risky[0][:120]}): plan it again")
        planned = bool(prompt) and not risky
        state = ShotState(shot, lines[shot - 1], keep, planned=planned, clip_ok=planned and clip_ok(shot))
        picked = _picked(repo, shot)
        if picked and "motion" in picked[-1].get("keep", []):  # owner: keep this take's motion, fix the rest
            state.motion_seed = int(picked[-1].get("seed", 1))
            state.keep.append(f"the motion of the current clip (same prompt, seed {state.motion_seed})")
        if saved := progress.get(shot):  # a run stopped mid-shot (killed for memory): carry on where it was
            state.spent, state.history = saved["spent"], saved["history"]
            look_tries[shot], redraws[shot] = saved["look_tries"], saved.get("redraws", 0)
            if saved.get("pending"):  # a fix chosen before the kill is rewarded by its check after the resume
                pending[shot] = saved["pending"][0], saved["pending"][1]

        def step(e: dict[str, Any], n: int = shot, s: ShotState = state) -> None:
            log({"shot": n} | e)
            if (kind := EVENTS.get(e.get("tool", ""), "")) == "still_changed":  # the continuity judge reads it afresh
                store.resolve(a.project, n)
            seen: dict[str, Any] = {"still_sha": file_sha(repo.shot_path(n)), "trace_ids": step_traces()}  # saw, asked
            chosen, gpu = decided.pop(n, []), step_minutes()
            if chosen:
                pending[n] = chosen, gpu
            elif e["tool"] == "check_still" and n in pending:
                learn(n, bool(s.still_ok))
            seen |= {"state": before.pop(n, None), "action": ":".join([e["tool"], *(d["arm"] for d in chosen)]),
                     "decisions": chosen or None, "propensity": math.prod(d["propensity"] for d in chosen),
                     "gpu_minutes": gpu, "reward": step_reward(e["tool"], e["result"], s.still_ok, gpu),
                     "reward_version": REWARD_VERSION}  # fmt: skip
            store.record_step(run_id, a.project, n, e | seen, {"spent": s.spent, "history": s.history,
                              "redraws": redraws.get(n, 0), "look_tries": look_tries.get(n, 0),
                              "pending": pending.get(n)}, kind)  # fmt: skip

        outcome = run_agent(state, decide, tools, step)
        if shot in pending:  # the shot ended before its fix was checked
            learn(shot, False)
        store.save_progress(a.project, shot, None)  # a finished or given-up shot starts fresh next run
        store.emit(a.project, "shot_finished", {"shot": shot, "outcome": outcome})
        print(f"shot {shot:02d}: {outcome}")
        if outcome != "finished":
            left.append(shot)
            open_shots.append(f"- shot {shot:02d}: {outcome}\n" + "\n".join(f"  {h}" for h in state.history))
    report = LOGS / f"{a.project}-open.md"
    report.write_text("# Shots the agent left open\n\n" + ("\n".join(open_shots) or "None.") + "\n")
    print(f"open shots: {left} (see {report}); every step: just trajectory {a.project}")
    return left


def _log(path: Path, event: dict[str, Any]) -> None:
    from nonsensical_studio.models.lake.contracts import AgentStep

    append_jsonl(path, [event | {"ts": _now()}], AgentStep)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _writer() -> Any:
    from nonsensical_studio.adapters.llm.script_writer import ScriptWriter

    return ScriptWriter(role_rules(_lessons(), "script"), role_rules(_lessons(), "packaging"))


def _script(topic: str) -> str:
    """The machine's `script` step: the research agent takes projects/<topic> from dossier to upload pack."""
    from nonsensical_studio.adapters.script.script_tools import script_state, script_tools
    from nonsensical_studio.application.agent.run_agent import run_script
    from nonsensical_studio.config import NARRATOR_WORDS_PER_SECOND

    rows = json.loads(p.read_text()) if (p := RESEARCH / "topics.json").exists() else []
    t: dict[str, str] = next((r["topic"] for r in rows if _slug(r["topic"]["name"]) == topic), {})
    brief = f"Title idea: {t['title']}. Angle: {t['angle']}. Hook: {t['hook_line']}" if t else ""
    root, writer = FsProject.scaffold(PROJECTS / topic).root, _writer()

    def dossier(name: str) -> dict[str, Any]:
        return _dossier(name.replace("-", " "), t.get("wikipedia_title", ""))

    tools = script_tools(root, writer, dossier, NARRATOR_WORDS_PER_SECOND, lambda name, real: _gather(root, name, real))
    return run_script(script_state(root, topic, brief), writer.step, tools,
                      lambda e: _log(LOGS / f"{topic}-script.jsonl", e))  # fmt: skip


def cmd_trajectory(a: argparse.Namespace) -> None:
    """Replay the agent's recorded steps for a topic (or one shot): run, engine, tool, result, model calls."""
    for r in _machine().trajectory(a.project, a.shot):
        print(
            f"{r['run_id']} v{r['engine']} shot {r['shot']:02d} #{r['n']} {r['tool']}: {r['result'][:160]}"
            f" [{len(r['trace_ids'])} model calls, still {r['still_sha']}, reward {r.get('reward')}]"
        )


def cmd_bandit(a: argparse.Namespace) -> None:
    """The strategy bandit's evidence, and what it and the hand ladder would earn on every logged choice."""
    from nonsensical_studio.domain.agent.bandit import ips, logged, probabilities

    store = _machine()
    ev = store.evidence(a.project)
    for (decision, b, arm), (wins, losses) in sorted(ev.items()):
        print(f"{decision} {b} {arm}: {wins:.2f} wins, {losses:.2f} losses")
    choices = logged(store.trajectory(a.project))
    bandit, ladder = ips(choices, lambda d: probabilities(ev, d)), ips(choices, lambda d: {d["ladder"]: 1.0})
    print(f"IPS over {len(choices)} logged choices: bandit {bandit:.3f}, ladder {ladder:.3f} (BANDIT={int(BANDIT)})")


def cmd_eval_agent(a: argparse.Namespace) -> None:
    """Score the thinker on knowledge/agent_cases.yaml; append the score to logs/agent_scores.jsonl."""
    import yaml

    from nonsensical_studio.application.agent.eval_agent import eval_agent
    from nonsensical_studio.models.lake.contracts import AgentScore

    path = ROOT / "knowledge" / "agent_cases.yaml"
    if not path.exists():
        raise SystemExit(f"no {path}: see docs/architecture.md, 'The agent', for the case format")
    thinkers: dict[str, Any] = {}

    def decide(state: Any, tools: dict[str, str], case: dict[str, Any]) -> dict[str, Any]:
        if case.get("agent") == "research":
            return thinkers.setdefault("", _writer()).step(state, tools)
        repo = _project(case["project"])
        thinker = thinkers.setdefault(case["project"], _thinker(repo))
        still = repo.root / case["still"] if case.get("still") else repo.shot_path(state.shot)
        return thinker.step(still, state, tools, _subject_rules(repo))

    rows, score = eval_agent(yaml.safe_load(path.read_text()) or [], decide)
    for r in rows:
        print(f"{'ok  ' if r['ok'] else 'MISS'} {r['id']}: picked {r['picked']} (expect {'/'.join(r['expect'])})"
              f" {r['instruction'][:120]}")  # fmt: skip
    print(f"agent: {sum(r['ok'] for r in rows)}/{len(rows)} right ({score:.0%})")
    line = {"model": llm_model(), "score": score, "cases": len(rows),
            "misses": [r["id"] for r in rows if not r["ok"]], "ts": _now()}  # fmt: skip
    append_jsonl(ROOT / "logs" / "agent_scores.jsonl", [line], AgentScore)


def _thinker(repo: FsProject) -> Any:
    from nonsensical_studio.adapters.llm.thinker import Thinker

    return Thinker(ROOT / "CLAUDE.md", judge_notes(repo.root), role_rules(_lessons(), "thinker"))


def _plan(repo: FsProject, thinker: Any, index: int, line: str, current: str, complaint: str) -> tuple[dict, list]:
    """Plan one shot past the prompt lint (drop the risky clause or plan again); return the plan and its risks."""
    plan = thinker.plan(repo.shot_path(index), line, current, complaint)
    if risky := blocking(plan["prompt"], _missing_part(repo)):  # a lesson from an earlier run says it will fail
        print(f"shot {index:02d}: the prompt lint says: {'; '.join(risky)}")
        if safe := drop_risky_clauses(plan["prompt"], _missing_part(repo)):
            plan["prompt"] = safe  # keep the plan, drop only the risky clause
        else:
            avoid = f"Your last prompt was rejected, do not reuse it: {plan['prompt']} Reason: {' '.join(risky)}"
            plan = thinker.plan(repo.shot_path(index), line, current, avoid)
        risky = blocking(plan["prompt"], _missing_part(repo))
    return plan, risky


def _apply_plan(path: Path, shot: int, plan: dict[str, Any]) -> None:
    """Write the plan's prompt and checks into animate.json, keeping the shot's other keys and its gate."""
    shots = _json(path)
    old = shots.get(str(shot))
    shots[str(shot)] = (old if isinstance(old, dict) else {}) | {
        k: plan[k] for k in ("prompt", "checks") if plan.get(k)
    }
    animate_spec(shots, str(path))
    path.write_text(json.dumps(shots, indent=1) + "\n")
    if plan.get("still_edit"):
        print(f"  shot {shot:02d}: the thinker suggests a still edit, not applied: {plan['still_edit']}")


def cmd_pick(a: argparse.Namespace) -> None:
    _pick(repo := _project(a.project), a.shot, repo.try_path(a.shot, a.seed))


def _pick(repo: FsProject, shot: int, src: Path) -> None:
    from nonsensical_studio.application.stills.edit_shots import keep

    if (dst := repo.shot_path(shot)).exists():  # never lost: the replaced still moves to edits/ with a timestamp
        aside = repo.edit_path(shot, "replaced")
        aside.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(dst, aside)
        keep(aside)
    shutil.copy(src, dst)
    print(f"shot {shot:02d} <- {src.name}")


def _warn(repo: FsProject, t: Any) -> None:
    """Caption spelling, opening, length, title and description lint (domain/script/packaging.py)."""
    from nonsensical_studio.domain.script import packaging

    if odd := caption_mismatches(repo.load_words(), repo.load_script().narration, repo.caption_fixes()):
        print(f"CHECK CAPTIONS: not in the script {odd} -> add spellings to fixes.json", file=sys.stderr)
    starts = [(text, shot.start) for shot, text in zip(t.shots, _lines(repo), strict=False)]
    animated = 1 in repo.animation_prompts() and 1 not in repo.intentional_stills()
    found = packaging.opening(starts, animated) + packaging.length(t.duration)
    upload, era_file = repo.root / "upload.md", repo.root / "era.json"
    era = read_era(era_file) if era_file.exists() else {}
    if upload.exists():
        text = upload.read_text()
        m = re.search(r"## Title\n+(.+)", text)
        found += packaging.title(m.group(1).strip(), era.get("myths", [])) if m else []
        d = re.search(r"## Description\n+(.+?)(\n## |\Z)", text, re.DOTALL)
        facts = [str(x.get("fact", "")) for x in era.get("events", [])]
        found += packaging.counts(d.group(1), facts) if d and era else []
    for line in found:
        print(f"packaging: {line}", file=sys.stderr)


def cmd_plan(a: argparse.Namespace) -> None:
    t = plan_timeline(repo := _project(a.project), duration)
    for k, (shot, sentence) in enumerate(zip(t.shots, _lines(repo), strict=True)):
        print(f"shot {k + 1:02d} @ {shot.start:5.2f}s  {shot.motion.value:<13} {sentence}")
    print(f"end {t.duration:.2f}s | hook {t.hook}")
    _warn(repo, t)


def cmd_reorder(a: argparse.Namespace) -> None:
    """Re-order or drop shots and their files; backs up to edits/reorder-<time>/ first; takes stay as history."""
    root = _project(a.project).root
    lines = [p for p in (root / "prompts.txt").read_text().splitlines() if p.strip()]
    mapping = reorder_map(a.order, len(lines))
    backup = root / "edits" / f"reorder-{_now(STAMP)}"
    for d in ["shots", "tries", "clips"]:
        shutil.copytree(root / d, backup / d) if (root / d).exists() else None
    for n in ["prompts.txt", "animate.json", "shot_plans.json", "still_identity.json", "narration.txt"]:
        shutil.copy(root / n, backup / n) if (root / n).exists() else None
    (backup / "map.json").write_text(json.dumps({"new_from_old": mapping}, indent=1))

    def moved(folder: str, pattern: str) -> None:  # old NN files -> new numbers, from the backup copy
        for old_file in sorted((backup / folder).glob(pattern)):
            (root / folder / old_file.name).unlink()
        for new, old in mapping.items():
            for f in sorted((backup / folder).glob(pattern.replace("??", f"{old:02d}"))):
                shutil.copy(f, root / folder / f.name.replace(f"{old:02d}", f"{new:02d}", 1))

    moved("shots", "??*.png")  # the current still and its dated earlier versions
    moved("shots", "??.prompt")  # the hash of the line each still was drawn from
    moved("tries", "??-*")  # pictures and their .prompt.txt sidecars
    if (backup / "clips").exists():
        moved("clips", "??.mp4")
    (root / "prompts.txt").write_text("\n".join(lines[old - 1] for old in mapping.values()) + "\n")
    back = {old: new for new, old in mapping.items()}
    for n in ["animate.json", "shot_plans.json", "still_identity.json"]:
        if (root / n).exists():
            out = {str(back[int(k)]): v for k, v in _json(root / n).items() if k.isdigit() and int(k) in back}
            (root / n).write_text(json.dumps(out, indent=1))
    print(f"re-ordered {len(mapping)} shots (new <- old: {mapping}); backup in {backup}")


def cmd_render(a: argparse.Namespace) -> None:
    timeline = plan_timeline(repo := _project(a.project), duration)
    _warn(repo, timeline)
    if overlaps := caption_overlaps(timeline.captions):
        print(f"CHECK CAPTIONS: on screen together {overlaps}", file=sys.stderr)
    if a.animated:
        stills = still_shots(plan_timeline(repo, duration, animated=True).shots, repo.intentional_stills())
        if stills:
            print(f"coverage: shots {stills} would play as stills (animate them, or mark them "
                  '"intentional_still": true in animate.json)', file=sys.stderr)  # fmt: skip
            if not a.allow_stills:
                raise SystemExit("coverage gate: red (pass --allow-stills for a review draft)")
    render_video(repo, duration, timed(ffmpeg_render, "ffmpeg"), a.animated)
    print(f"wrote {repo.animated_video_path() if a.animated else repo.video_path()}")


def cmd_music(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.audio.ace_step import AceStepMusic  # heavy, separate environment

    generate_music(repo := _project(a.project), timed(AceStepMusic(), "ace-step"), duration, a.style, a.seed)
    print(f"wrote {repo.music_path()} (re-render to mix it in)")


def cmd_thumbnail(a: argparse.Namespace) -> None:
    make_thumbnail(repo := _project(a.project), slab_thumbnail, a.lines or None)
    print(f"wrote {repo.thumbnail_path()}")


def _produce(topic: str, agent: bool = True) -> list[int]:
    """Voice, stills, the per-shot agent, render and thumbnail, each skipped while its output is fresh."""
    from nonsensical_studio.application.machine.produce import produce

    repo, ns = _project(topic), argparse.Namespace(project=topic, lines=None, animated=agent, allow_stills=True)
    shots = argparse.Namespace(project=topic, profile="a14b-576", candidates=2)
    run = (lambda only: _agent(argparse.Namespace(**vars(shots), shots=only))) if agent else None
    return produce(repo, lambda: _voice(repo), lambda: _stills(repo), lambda: cmd_render(ns), lambda: cmd_thumbnail(ns),
                   run, LOGS / f"{topic}-open.md")  # fmt: skip


def cmd_make(a: argparse.Namespace) -> None:
    """Voice, stills, render and thumbnail; --mode video runs the per-shot agent before the render."""
    video, repo = a.mode == "video", _project(a.project)
    left = _produce(a.project, agent=video)
    out = repo.animated_video_path() if video else repo.video_path()
    print(f"ready for review: {out} and {repo.thumbnail_path()}" + (f"; open shots {left}" if left else ""))


def _print_topics(rows: list[dict[str, Any]]) -> None:
    """Ranked backlog rows, as saved in research/topics.json."""
    for i, r in enumerate(rows, start=1):
        rejected = f"  [rejected: {r['rejected']}]" if r["rejected"] else ""
        print(f"{i:2d}. {r['score']:+.2f}  {r['topic']['title']}{rejected}")
        print(f"      hook: {r['topic']['hook_line']}  | {', '.join(r['reasons'][:3])}")


def _research(niche: str = "absurd and surprising history", count: int = 15) -> list[Any]:
    from nonsensical_studio.adapters.llm.topic_ideas import TopicIdeas

    playbook = RESEARCH / "playbook.md"
    ideas = TopicIdeas(playbook.read_text() if playbook.exists() else "", benchmark_digest(JsonBenchmarks(RESEARCH)))
    return research_topics(ideas, WikipediaPageviews(), JsonBacklog(RESEARCH), niche, count,
                           trends=GoogleTrends(RESEARCH))  # fmt: skip


def cmd_research(a: argparse.Namespace) -> None:
    from dataclasses import asdict

    _print_topics([asdict(s) for s in _research(a.niche, a.count)])


def cmd_benchmark(a: argparse.Namespace) -> None:
    store = JsonBenchmarks(RESEARCH)
    if a.refresh:
        from nonsensical_studio.adapters.research.ytdlp_benchmarks import YtdlpBenchmarks

        summaries = refresh_benchmarks(YtdlpBenchmarks(), store)
    else:
        from nonsensical_studio.domain.research.benchmarks import summarise

        summaries = [summarise(c.handle, store.load(c.handle)) for c in store.channels()]
    for s in summaries:
        print(f"{s.handle}: {s.videos} shorts | median {s.median_views / 1e6:.1f}M views | median {s.median_seconds}s"
              f" | CAPS-word titles {s.caps_word_share:.0%}")  # fmt: skip
        for title in s.top_titles:
            print(f"    {title}")


def cmd_topics(a: argparse.Namespace) -> None:
    if not (path := RESEARCH / "topics.json").exists():
        sys.exit("no backlog yet: run `just research`")
    _print_topics(json.loads(path.read_text())[: a.top])


BENCH_PROMPT = "A brown and white goat standing on a fence post at sunrise, farmyard behind"
BENCH_TEXT = "Long ago, a goat climbed onto a roof... and simply stayed there. It even tried to sing."


def cmd_bench(a: argparse.Namespace) -> None:
    """Same inputs every run, so timings compare across optimisations (see the lake explorer's Jobs tab)."""
    (out := LOGS / "bench").mkdir(parents=True, exist_ok=True)
    if "flux" in a.models:
        flux = timed(FluxSchnell(), "flux-schnell", a.tag)
        for seed in (1, 2, 3):
            flux.generate(BENCH_PROMPT, seed, out / f"flux-{seed}.png")
    if "voice" in a.models:
        timed(ChatterboxVoice(), "chatterbox", a.tag).synthesize(BENCH_TEXT, out / "voice.wav")
    if "whisper" in a.models:
        timed(WhisperTranscriber(), "whisper", a.tag).transcribe(out / "voice.wav")
    if "music" in a.models:
        from nonsensical_studio.adapters.audio.ace_step import AceStepMusic

        timed(AceStepMusic(), "ace-step", a.tag).generate("light playful brass march", 10.0, 1, out / "music.wav")
    print(f"bench done; see {LOGS / 'timings.jsonl'} or the lake explorer's Jobs tab")


def cmd_wan_profile(a: argparse.Namespace) -> None:
    """Median seconds per phase and step, and swap, per Wan setting, from logs/wan_profile.jsonl."""
    from nonsensical_studio.adapters.animation.wan_animator import PROFILES
    from nonsensical_studio.domain.animation.wan_profile import summarise, table

    lines = PROFILES.read_text().splitlines() if PROFILES.exists() else []
    rows = [json.loads(line) for line in lines if line.strip()][-a.last :]
    print(table(summarise(rows)) if rows else f"no profiles yet in {PROFILES}: animate a take first")


def cmd_perf(a: argparse.Namespace) -> None:
    """Median seconds, load and compute stages, and swap per kind of model call, from logs/traces.jsonl."""
    from nonsensical_studio.adapters.llm.trace import TRACES
    from nonsensical_studio.domain.project.perf import summarise, table

    spans = [json.loads(line) for line in TRACES.read_text().splitlines()[-a.last :]] if TRACES.exists() else []
    print(table(summarise(spans)) if spans else f"no model calls yet in {TRACES}")


def cmd_used(a: argparse.Namespace) -> None:
    JsonBacklog(RESEARCH).mark_used(a.name)
    print(f"marked used: {a.name}")


def _machine() -> Any:
    from nonsensical_studio.adapters.machine.store import SqliteMachine

    return SqliteMachine(MACHINE_DB)


def _review_queue(store: Any) -> str:
    """logs/review-queue.md (application/machine/produce.py), rewritten after every change."""
    from nonsensical_studio.application.machine.produce import review_queue

    text = review_queue(store, lambda t: FsProject(PROJECTS / t).animated_video_path())
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "review-queue.md").write_text(text)
    return text


def cmd_machine(a: argparse.Namespace) -> None:
    """One step per call (`--once`), the topics table (`--status`), or a new topic (`--add`); docs/architecture.md."""
    from nonsensical_studio.adapters.publish.folder import preview_gif, publish_to_folder
    from nonsensical_studio.application.machine.produce import production_steps
    from nonsensical_studio.application.machine.run_machine import run_once
    from nonsensical_studio.config import EXPORTS, PUBLISH_TARGET

    store = _machine()
    if a.add:
        print(f"{a.add}: {'added as an idea' if store.add(a.add) else 'already in the machine'}")

    def research(_: str) -> str:  # refreshes the ranked backlog and adds its top new ideas
        names = [_slug(s.topic.name) for s in _research() if not s.rejected]
        return f"backlog ranked; new ideas: {', '.join(n for n in names[:3] if store.add(n)) or 'none'}"

    steps = {"research": research, "script": _script, **production_steps(_produce, LOGS / "review-queue.md"),
             "publish": lambda t: publish_to_folder(PROJECTS / t, EXPORTS, preview_gif)}  # fmt: skip
    if a.once:
        print(run_once(store, steps, audience=PUBLISH_TARGET != "folder"))
    _review_queue(store)
    if a.status or not (a.once or a.add):
        for r in store.topics():
            approved = "approved" if r["approved"] else ""
            print(f"{r['topic']:40} {r['state']:16} {r['attempts']} failed runs  {approved:9} {r['updated']}")


def cmd_review_queue(a: argparse.Namespace) -> None:
    print(_review_queue(_machine()), end="")


def cmd_approve(a: argparse.Namespace) -> None:
    print(f"{a.topic}: {'approved' if (store := _machine()).approve(a.topic) else 'not awaiting review'}")
    _review_queue(store)


def cmd_reject(a: argparse.Namespace) -> None:
    """The owner's no: a human label on the take on screen, and the topic back to produced to redo that shot."""
    cmd_review(a)
    moved = (store := _machine()).reject(a.project, a.note)
    print(f"{a.project}: {'back to produced, the agent redoes the shot' if moved else 'not awaiting review'}")
    _review_queue(store)


def o(*flags: str, **kw: Any) -> tuple[tuple[str, ...], dict[str, Any]]:
    """One argparse argument: o("--seed", type=int, default=1)."""
    return flags, kw


SHOTS, SHOTS1 = o("shots", type=int, nargs="*"), o("shots", type=int, nargs="+")
LABEL = [
    o("note", help="'m:ss what is wrong' (time of the animated short)"),
    o("-c", "--category", required=True, choices=CATEGORIES),
    o("--shot", type=int, help="label this shot instead of the one at the time"),
    o("--keep", nargs="+", choices=ASPECTS, help="what is good in this take and must stay"),
]
F = "store_true"
COMMANDS: list[tuple[str, Callable[[argparse.Namespace], None], bool, str, list[Any]]] = [
    ("research", cmd_research, False, "propose, measure and rank topics into research/topics.json",
     [o("--niche", default="absurd and surprising history"), o("--count", type=int, default=15)]),
    ("benchmark", cmd_benchmark, False, "what works on the channels we learn from (research/benchmarks.json)",
     [o("--refresh", action=F, help="read their latest Shorts (yt-dlp, metadata)")]),
    ("topics", cmd_topics, False, "show the ranked backlog", [o("--top", type=int, default=10)]),
    ("used", cmd_used, False, "mark a topic as made", [o("name")]),
    ("new", cmd_new, True, "scaffold a project folder",
     [o("--write", action=F, help="then the research agent writes the dossier, script, subject and upload pack")]),
    ("voice", cmd_voice, True, "narration + word timings", []),
    ("era", cmd_era, True, "research the story's era (people, looks, places, dress, events) -> era.json",
     [o("--topic", default="", help="the story in words (default: the project name)"),
      o("--wikipedia", default="", help="exact Wikipedia article title (default: the topic)"),
      o("--check", action=F, help="only validate era.json and its line links"),
      o("--lines", action=F, help="re-tie a rewritten script's lines to the dossier's events")]),
    ("gather", cmd_gather, True, "real pictures of a real subject (refs/subject.yaml) from open archives -> refs/real/",
     [o("--query", default="", help="search words (default: the subject's name)"), o("--limit", type=int, default=30)]),
    ("reorder", cmd_reorder, True, "re-order or drop shots (stills, tries, prompts, animate.json); backs up first",
     [o("order", type=int, nargs="+", help="old shot numbers in their new order, e.g. 3 1 2 5 6")]),
    ("judge-stills", cmd_judge_stills, True, "judge stills vs their line + era dossier; eval on owner labels",
     [SHOTS, o("--labels", action=F, help="also judge every owner-labelled still and score the judge"),
      o("--tries", action=F, help="judge and rank every try of the shots instead"),
      o("--pick", action=F, help="with --tries: use the best picture as each shot's still")]),
    ("models", cmd_models, False, "model weights in our S3 bucket (VersityGW): store from the HF cache, list",
     [o("action", choices=("store", "list")), o("repo_ids", nargs="*"),
      o("--licence", default="", help="the model card's licence id, e.g. apache-2.0")]),
    ("shots", cmd_shots, True, "generate pictures",
     [o("--hook-tries", type=int, default=3, help="versions of the opening shot to pick from"),
      o("--only", type=int, nargs="+", help="shot numbers to make alternatives for"),
      o("--tries", type=int, default=2, help="alternatives per shot with --only")]),
    ("edit", cmd_edit, True, "edit shots in place with Qwen-Image-Edit (keeps originals in edits/)",
     [SHOTS1, o("--steps", type=int, default=8, help="4 or 8: Lightning LoRA; 20: slow, most faithful"),
      o("--instruction", help="defaults to the project's edit_prompt.txt"),
      o("--seed", type=int, default=1, help="try another seed if an edit removes too much"),
      o("--from-current", action=F, help="edit the current still, not the original"),
      o("--reference", nargs="*", default=[], help="shot numbers or picture files passed as extra pictures")]),
    ("pick", cmd_pick, True, "use an alternative as the shot", [o("shot", type=int), o("seed", type=int)]),
    ("plan", cmd_plan, True, "print when each shot starts", []),
    ("render", cmd_render, True, "render short.mp4",
     [o("--animated", action=F, help="use clips/NN.mp4 -> short-animated.mp4"),
      o("--allow-stills", action=F, help="render a draft even if the coverage gate is red")]),
    ("animate", cmd_animate, True, "animate shots from animate.json with Wan 2.2 -> clips/NN.mp4",
     [SHOTS, o("--steps", type=int, default=40),
      o("--width", type=int, default=704, help="native 704x1280; the worker frees the text encoder"),
      o("--height", type=int, default=1280),
      o("--candidates", type=int, default=3, help="clips per shot; the best usable one is kept"),
      o("--guidance", type=float, default=5.0),
      o("--cache", type=float, default=0.0, help="FirstBlockCache threshold (0 = off, try 0.05)"),
      o("--profile", choices=sorted(ANIMATE_PROFILES), help="model profile (config.ANIMATE_PROFILES)"),
      o("--force", action=F, help="animate despite prompt-lint warnings"),
      o("--no-eval", action=F, help="skip the eval-gate check before animating"),
      o("--no-judge", action=F, help="metrics only, no vision judge")]),
    ("agent", cmd_agent, True, "the thinker runs each shot as an agent until it passes, then render",
     [SHOTS, o("--profile", default="a14b-576", choices=sorted(ANIMATE_PROFILES)),
      o("--candidates", type=int, default=2, help="takes per animate call")]),
    ("review", cmd_review, True, "label the take on screen at a time: review <p> '0:31 nothing moves' -c frozen",
     LABEL),
    ("stills-check", cmd_stills_check, True, "same subject in every still? (identity to a reference still)",
     [o("--reference", default="", help="shot number or picture (default refs/subject.png)"),
      o("--image", help="with --label: label this picture instead of the shot's current still"),
      o("--tries", action=F, help="rank the current tries of every shot by identity"),
      o("--label", nargs="+", help='N same_subject|other_subject|wrong_subject|good "note": the owner\'s label')]),
    ("learn", cmd_learn, True, "after a run: the identity bar and terminal rewards from the owner's labels", []),
    ("bandit", cmd_bandit, True, "the strategy bandit's evidence and its IPS estimate against the ladder", []),
    ("think", cmd_think, True, "plan motion prompts, judge checks and still edits -> shot_plans.json",
     [o("shots", type=int, nargs="*", help="default: every shot"),
      o("--apply", action=F, help="also write each plan's prompt and checks to animate.json"),
      o("--complaint", nargs="*", help="what was wrong with the last take")]),
    ("music", cmd_music, True, "generate a background music bed (music/bed.wav)",
     [o("style", help='e.g. "1940s military march, snare and brass, light, warm"'), o("--seed", type=int, default=1)]),
    ("thumbnail", cmd_thumbnail, True, "render thumbnail.png",
     [o("lines", nargs="*", help="title lines (default: hook.txt)")]),
    ("make", cmd_make, True, "voice + shots + render + thumbnail, skipping fresh work (+ the agent with --mode video)",
     [o("--mode", choices=("image", "video"), default="image",
        help="image: text -> image (stills with push-in); video: text -> image -> video (the per-shot agent)")]),
    ("wan-profile", cmd_wan_profile, False,
     "median seconds per phase and swap per Wan setting (logs/wan_profile.jsonl)",
     [o("--last", type=int, default=200, help="only the last N takes")]),
    ("perf", cmd_perf, False, "where time and swap go per kind of model call (logs/traces.jsonl)",
     [o("--last", type=int, default=2000, help="only the last N calls")]),
    ("bench", cmd_bench, False, "time each model on fixed inputs (logs/timings.jsonl)",
     [o("models", nargs="*", default=["flux", "voice", "whisper", "music"]),
      o("--tag", default="baseline", help="label for this run, e.g. baseline or flux-worker")]),
    ("trajectory", cmd_trajectory, True, "replay the agent's recorded steps (machine.db trajectory_steps)",
     [o("--shot", type=int)]),
    ("eval-agent", cmd_eval_agent, False, "does the thinker pick a right tool in known situations?", []),
    ("eval-gate", cmd_eval_gate, False, "re-check gate + judge on every labelled take -> docs/gate-results.md",
     [o("projects", nargs="*"), o("--no-judge", action=F)]),
    ("lake", cmd_lake, False, "build the data lake: bronze (SCD2) + feature store (SCD1); docs/data-lake.md",
     [o("projects", nargs="*"),
      o("--retire", nargs="+", metavar="MEDIA_ID", help="mark live=False and delete the stored bytes"),
      o("--reason", default="owner", help="why, kept in bronze history"),
      o("--no-embed", action=F, help="skip CLIP embeddings (e.g. while Wan is running)")]),
    ("machine", cmd_machine, False, "move topics idea -> published, one step per --once call (machine.db)",
     [o("--once", action=F, help="run the next step"), o("--status", action=F, help="the topics table"),
      o("--add", metavar="TOPIC", help="add a topic as an idea")]),
    ("approve", cmd_approve, False, "approve a Short awaiting review: the machine publishes it", [o("topic")]),
    ("reject", cmd_reject, True, "label the take on screen and send the topic back to produced", LABEL),
    ("review-queue", cmd_review_queue, False, "the Shorts awaiting review -> logs/review-queue.md", []),
    ("lake-ui", cmd_lake_ui, False, "explore the lake in the browser: SQL, BM25, ANN, media (localhost)",
     [o("--port", type=int, default=8766), o("--host", default="127.0.0.1"), o("--no-open", action=F)]),
]  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(prog="studio")
    sub = p.add_subparsers(required=True)
    for name, fn, project, help_, opts in COMMANDS:
        sp = sub.add_parser(name, help=help_)
        for flags, kw in [o("project")] * project + opts:
            sp.add_argument(*flags, **kw)
        sp.set_defaults(fn=fn)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
