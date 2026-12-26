"""Composition root: wires adapters into use cases. Run through the justfile."""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.audio.chatterbox_voice import ChatterboxVoice
from nonsensical_studio.adapters.audio.whisper_transcriber import WhisperTranscriber
from nonsensical_studio.adapters.llm.judges import ask_traits, judge_notes
from nonsensical_studio.adapters.llm.llm import model as llm_model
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
from nonsensical_studio.application.make_short import make_short
from nonsensical_studio.application.render.make_thumbnail import make_thumbnail
from nonsensical_studio.application.render.plan_timeline import plan_timeline
from nonsensical_studio.application.render.render_video import render_video
from nonsensical_studio.application.research.refresh_benchmarks import benchmark_digest, refresh_benchmarks
from nonsensical_studio.application.research.research_topics import research_topics
from nonsensical_studio.application.stills.generate_shots import generate_shots
from nonsensical_studio.config import (
    ANIMATE_PROFILES,
    LOGS,
    PROJECTS,
    RESEARCH,
    ROOT,
    prompt_file,
    prompt_files,
    query_files,
)
from nonsensical_studio.domain.animation.takes import ASPECTS, CATEGORIES
from nonsensical_studio.domain.render.captions import caption_overlaps
from nonsensical_studio.domain.render.mismatches import caption_mismatches
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.research.topic import ScoredTopic
from nonsensical_studio.ports import ClipJudge, ClipScorer, Lake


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
    print(f"created {PROJECTS / a.project}: fill narration.txt, prompts.txt (one per sentence), hook.txt")


def cmd_voice(a: argparse.Namespace) -> None:
    generate_voice(_project(a.project), timed(ChatterboxVoice(), "chatterbox"), timed(WhisperTranscriber(), "whisper"))
    print("voice and word timings done")


def _require_era(repo: FsProject) -> dict[str, Any]:
    """Pictures and plans need the era dossier first (owner, 2026-12-13): no era.json, no pictures."""
    from nonsensical_studio.domain.script.era import problems

    path = repo.root / "era.json"
    if not path.exists():
        sys.exit(f"no era dossier for {repo.root.name}: run `just era {repo.root.name}` first")
    era = read_era(path)
    lines = len(split_sentences(repo.load_script().narration))
    for p in problems(era, lines):
        print(f"era: {p}", file=sys.stderr)
    return era


def cmd_era(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.llm.era import Era
    from nonsensical_studio.domain.script.era import problems, unhedged

    repo = _project(a.project)
    path = repo.root / "era.json"
    narration = split_sentences(repo.load_script().narration) if (repo.root / "narration.txt").exists() else []
    if a.lines:
        from nonsensical_studio.adapters.llm.era import link_lines

        dossier = read_era(path)
        dossier["lines"] = link_lines(dossier, narration)
        path.write_text(json.dumps(dossier, indent=1))
    elif not a.check:
        if path.exists():
            shutil.copy(path, repo.root / f"era-{time.strftime('%Y%m%d-%H%M%S')}.json")
        topic = a.topic or a.project.replace("-", " ")
        from nonsensical_studio.adapters.research.wikipedia_sources import fetch

        sources = fetch(a.wikipedia or topic)
        print(f"researching the era of {topic!r} from {len(sources)} Wikipedia/Wikidata pages (several minutes)")
        path.write_text(json.dumps(Era(prompt_file("era.md")).research(topic, sources, narration), indent=1))
    dossier = read_era(path)
    found = problems(dossier, len(narration)) + unhedged(dossier, narration)
    print("\n".join(f"era: {p}" for p in found) or f"era dossier ok: {path}")
    if narration:  # script length at the narrator's measured pace, before any voice is made
        from nonsensical_studio.config import NARRATOR_WORDS_PER_SECOND
        from nonsensical_studio.domain.script.packaging import estimate_seconds, length, opening

        secs = estimate_seconds(" ".join(narration), NARRATOR_WORDS_PER_SECOND)
        print(f"script: about {secs} s in the narrator's voice")
        starts, t0 = [], 0.0
        for line in narration:  # estimated start of each line, for the opening lint before any voice exists
            starts.append((line, t0))
            t0 += estimate_seconds(line, NARRATOR_WORDS_PER_SECOND)
        for w in length(secs) + opening(starts, True):
            print(f"packaging: {w}", file=sys.stderr)
    if found and a.check:
        sys.exit(1)


def _judge_tries(repo: FsProject, shots: list[int], lines: list[str], era: dict[str, Any], judge: Any,
                 cache: Path) -> dict[int, Path]:  # fmt: skip
    """Judge every current try of these shots and the shot's still (4 at a time), list them per shot, passing ones
    first, and return the best picture per shot."""
    import re
    from concurrent.futures import ThreadPoolExecutor

    from nonsensical_studio.application.stills.judge_stills import judge_stills

    current = re.compile(r"^\d\d-\d+\.png$")  # NN-SEED.png; kept-aside tries carry a timestamp
    tries = [(n, p) for n in shots for p in sorted(repo.root.glob(f"tries/{n:02d}-*.png")) if current.match(p.name)]
    tries += [(n, repo.shot_path(n)) for n in shots if repo.shot_path(n).exists()]
    with ThreadPoolExecutor(4) as pool:  # each call writes the cache; collect first, then save once

        def one(t: tuple[int, Path]) -> tuple[tuple[int, Path], Any]:
            try:
                return t, judge_stills({t[0]: t[1]}, lines, era, judge, cache)
            except Exception as e:  # one failed call (limit, timeout, no JSON) skips that try; rerun to fill it in
                print(f"  could not judge {t[1].name}: {type(e).__name__}", file=sys.stderr)
                return t, None

        results = [r for r in pool.map(one, tries) if r[1] is not None]
    best: dict[int, Path] = {}
    for n in shots:
        rows = [(t[1], v[n][1]) for t, v in results if t[0] == n]
        rows.sort(
            key=lambda r: (not r[1].passed, len(r[1].categories), r[0].parent.name != "shots")
        )  # ties keep the still
        print(f"shot {n:02d}:")
        for path, v in rows:
            print(f"  {'PASS' if v.passed else 'fail'} {path.name}: {','.join(v.categories)}  {v.reasons[:220]}")
        if rows:
            best[n] = rows[0][0]
    return best


def _reference(repo: Any, value: str = "") -> Path:
    """The subject's reference picture: a shot number, a file (relative to the project), or by default
    refs/subject.png, falling back to shot 1 for projects without one."""
    if value.isdigit():
        return Path(repo.shot_path(int(value)))
    if value:
        path = Path(value)
        return path if path.is_absolute() else repo.root / path
    ref = repo.root / "refs" / "subject.png"
    return ref if ref.exists() else Path(repo.shot_path(1))


def _subject_rules(repo: Any) -> str:
    """refs/subject.yaml (must / never traits) as judge rule lines; empty without the file."""

    from nonsensical_studio.domain.stills.subject import traits_text

    path = repo.root / "refs" / "subject.yaml"
    return traits_text(read_subject(path))


def _still_judge(repo: Any) -> Any:
    """The still judge built from prompts/still_judge.md + still-judge lessons, with the owner-approved reference
    picture of the subject (projects/<p>/refs/subject.png) when there is one: identity is judged against the
    picture the owner approved, not the written description (Stubby v2: FLUX's dog was approved as Stubby)."""

    from nonsensical_studio.domain.llm.context import judge_rules

    lessons = _lessons()
    template = prompt_file("still_judge.md").read_text()
    rules = judge_rules(lessons, "still-judge")
    ref = repo.root / "refs" / "subject.png"
    reference = ref if ref.exists() else None
    from nonsensical_studio.adapters.llm.judges import StillJudge

    notes = "\n".join(n for n in (judge_notes(repo.root), _subject_rules(repo)) if n)
    return StillJudge(template, rules, notes, reference)


def cmd_judge_stills(a: argparse.Namespace) -> None:
    """Judge each still against its narration line and the era dossier (blocks severity 3), and report how the
    judge does on the owner's still labels (recall on faults, false alarms on good stills)."""

    from nonsensical_studio.application.stills.judge_stills import judge_stills

    repo = _project(a.project)
    era = _require_era(repo)
    lines = split_sentences(repo.load_script().narration)
    judge = _still_judge(repo)
    stills = {int(p.stem): p for p in sorted(repo.root.glob("shots/[0-9][0-9].png"))}
    if a.shots:
        stills = {k: v for k, v in stills.items() if k in a.shots}
    labels = _still_labels(repo.root) if a.labels else []
    cache = repo.root / "still_verdicts.json"
    if a.tries:
        best = _judge_tries(repo, a.shots or sorted(stills), lines, era, judge, cache)
        from nonsensical_studio.application.stills.judge_stills import sha as still_sha

        good = {e["sha"] for e in _still_labels(repo.root) if e["category"] == "good"}
        for shot, path in sorted(best.items()) if a.pick else ():
            if path == repo.shot_path(shot) or still_sha(repo.shot_path(shot)) in good:  # the owner's "good" stays
                continue
            _pick(repo, shot, path)
        return
    verdicts = judge_stills(stills, lines, era, judge, cache)
    blocked = []
    for shot, (sha, v) in sorted(verdicts.items()):
        if shot < 1000:
            print(f"still {shot:02d} ({sha}): {'ok' if v.passed else 'BLOCKED ' + ','.join(v.categories)}")
            if v.reasons:
                print(f"    {v.reasons[:400]}")
            blocked += [] if v.passed else [shot]
    from nonsensical_studio.application.stills.judge_stills import judge_labelled
    from nonsensical_studio.domain.stills.still_judge import eval_still_judge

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
    """Model weights in our own S3 bucket (VersityGW): `store REPO_ID --licence L` copies the local HF snapshot in,
    `list` shows what is stored."""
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


def cmd_fix_stills(a: argparse.Namespace) -> None:
    """Judge -> edit -> judge again (owner, 2026-12-13: use the models to fix what the evals find). Each blocked
    still gets a Qwen edit built from the judge's severe findings (with the approved reference picture when the
    animal or a person is wrong); an edit is kept only if it removes severe problems without adding new ones."""

    from nonsensical_studio.adapters.stills.qwen_edit import QwenImageEdit
    from nonsensical_studio.application.stills.edit_shots import edit_shots
    from nonsensical_studio.application.stills.judge_stills import judge_stills
    from nonsensical_studio.domain.stills.still_fix import better, instruction, needs_reference

    repo = _project(a.project)
    era = _require_era(repo)
    lines = split_sentences(repo.load_script().narration)
    judge = _still_judge(repo)
    editor = timed(QwenImageEdit(steps=a.steps), "qwen-image-edit", f"{a.steps}step")
    cache = repo.root / "still_verdicts.json"
    for shot in a.shots:
        for round_ in range(1, a.rounds + 1):
            still = repo.shot_path(shot)
            _, v = judge_stills({shot: still}, lines, era, judge, cache)[shot]
            if v.passed:
                print(f"still {shot:02d}: passes the judge")
                break
            ref = _reference(repo, a.reference)
            refs = (ref,) if needs_reference(v.reasons) and ref != repo.shot_path(shot) else ()
            text = instruction(v.reasons, " (picture 2 shows how the dog must look)" if refs else "")
            print(f"still {shot:02d} round {round_}: {','.join(v.categories)} -> edit: {text[:300]}")
            before = repo.root / "edits" / f"{shot:02d}-before-fix.png"
            shutil.copy(still, before)
            edit_shots(repo, editor, [shot], text, a.seed + round_ - 1, True, refs)
            try:
                _, after = judge_stills({shot: still}, lines, era, judge, cache)[shot]
            except Exception:  # an unjudged edit must never stay in place (usage limit hit mid-run, 2026-12-13)
                shutil.copy(
                    still, repo.root / "edits" / f"{shot:02d}-unjudged-fix-{time.strftime('%Y%m%d-%H%M%S')}.png"
                )
                shutil.copy(before, still)
                raise
            if better(v.categories, after.categories):
                print(f"  kept: {','.join(after.categories) or 'passes'}")
            else:
                kept = repo.root / "edits" / f"{shot:02d}-rejected-fix-{time.strftime('%Y%m%d-%H%M%S')}.png"
                shutil.copy(still, kept)  # never lose a generated picture
                shutil.copy(before, still)
                print(f"  reverted (edit gave {','.join(after.categories) or 'nothing'}; kept as {kept.name})")


def cmd_shots(a: argparse.Namespace) -> None:
    _require_era(_project(a.project))
    written = generate_shots(_project(a.project), timed(FluxSchnell(), "flux-schnell"), a.hook_tries, a.only, a.tries)
    print("\n".join(written) or "nothing to generate")


def cmd_edit(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.stills.qwen_edit import QwenImageEdit
    from nonsensical_studio.application.stills.edit_shots import edit_shots

    repo = _project(a.project)
    instruction = a.instruction or (repo.root / "edit_prompt.txt").read_text().strip()
    editor = timed(QwenImageEdit(steps=a.steps), "qwen-image-edit", f"{a.steps}step")
    refs = tuple(_reference(repo, r) for r in a.reference)
    print("\n".join(edit_shots(repo, editor, a.shots, instruction, a.seed, a.from_current, refs)))


def _headless(repo: FsProject) -> bool:
    return "headless" in judge_notes(repo.root).lower()


def cmd_animate(a: argparse.Namespace) -> None:
    from nonsensical_studio.application.animation.animate_shots import animate_shots

    os.environ.setdefault("LLM_KEEP_ALIVE", "0")  # free the judge's memory before each Wan take
    from nonsensical_studio.domain.animation.prompt_rules import ADVICE_ONLY, lint

    repo = _project(a.project)
    prompts = repo.animation_prompts()
    if missing := [s for s in a.shots if s not in prompts]:
        print(f"shots {missing}: no prompt in animate.json, skipped (they play as stills)", file=sys.stderr)
        a.shots = [s for s in a.shots if s in prompts]
        if not a.shots:
            return
    blocking = []
    for index in a.shots or sorted(prompts):
        for category, warning in lint(prompts.get(index, ""), _headless(repo)):
            print(f"shot {index:02d}: {warning}", file=sys.stderr)
            blocking += [] if category in ADVICE_ONLY else [index]
    if blocking and not a.force:
        raise SystemExit(f"prompt lint: risky prompts in shots {sorted(set(blocking))}; reword or pass --force")
    if not a.no_eval:
        # every labelled take from every project (a new project has none: checking only it would always be green)
        _eval(_labelled_projects(), judge=not a.no_judge)
    scorer, judge = _scorer(repo), None if a.no_judge else _judge(repo)
    animator, frames = _animator(a), _frames(repo)
    takes = animate_shots(repo, animator, scorer, a.shots or None, a.candidates, frames, judge, a.profile or "")
    print("\n".join(takes))


def _frames(repo: FsProject) -> dict[int, int]:
    """Clip length per shot, from the narration timeline."""
    from nonsensical_studio.domain.render.transitions import frames_for, segment_seconds

    shots = plan_timeline(repo, duration).shots
    return {k: frames_for(s) for k, s in enumerate(segment_seconds([s.duration for s in shots]), start=1)}


def _animator(a: argparse.Namespace) -> Any:
    """Wan 2.2 with a named profile's settings (config.ANIMATE_PROFILES), or the explicit ones in `a`."""
    from nonsensical_studio.adapters.animation.wan_animator import WanAnimator

    if a.profile:  # a named profile sets the model and its settings (config.ANIMATE_PROFILES)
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

    subject_file = repo.root / "subject.txt"  # what to track for shape changes, e.g. "a white chicken"
    subject = subject_file.read_text().strip() if subject_file.exists() else None
    ref = repo.root / "refs" / "subject.png"
    return timed(WorkerClipScorer(subject, ref if ref.exists() else None), "clip-scorer")


def _judge(repo: FsProject) -> ClipJudge:
    from nonsensical_studio.adapters.llm.judges import ClipJudge
    from nonsensical_studio.domain.llm.context import judge_rules

    lessons = _lessons()
    template = prompt_file("judge.md").read_text()
    notes = "\n".join(n for n in (judge_notes(repo.root), _subject_rules(repo)) if n)
    args = (repo.work_dir() / "judge", notes, template, judge_rules(lessons))
    return timed(ClipJudge(*args), "judge")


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
        from nonsensical_studio.domain.animation.takes import caught, explicit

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


SCORES = ROOT / "logs" / "judge_scores.jsonl"  # one line per eval run: is each judge version getting better?
OPPORTUNITIES = ROOT / "datasets" / "finetune_opportunities.jsonl"  # every disagreement with an owner label


def _track(kind: str, version: str, score: dict[str, int], misses: list[dict[str, Any]]) -> None:
    """Log the judge's score on the owner's labels and keep each disagreement (once per judge version) as a
    fine-tuning opportunity: the examples to train the open judge on later."""
    from nonsensical_studio.models.lake.contracts import JudgeScore

    read = lambda p: read_jsonl(p, JudgeScore)  # noqa: E731
    for r in [r for r in read(SCORES) if r["kind"] == kind][-3:]:
        print(f"  earlier {r['ts'][:10]} {r['version']}: caught {r['caught']}/{r['faults']}, "
              f"false alarms {r['false_alarms']}/{r['goods']}")  # fmt: skip
    ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    seen = {(r["kind"], r["id"], r["version"]) for r in read(OPPORTUNITIES)}
    new = [{"ts": ts, "kind": kind, "version": version, **m} for m in misses if (kind, m["id"], version) not in seen]
    for path, rows in ((SCORES, [{"ts": ts, "kind": kind, "version": version, **score}]), (OPPORTUNITIES, new)):
        append_jsonl(path, rows, JudgeScore)
    print(f"  logged to {SCORES.name}; {len(new)} new fine-tuning opportunities in {OPPORTUNITIES.name}")


def _labelled_projects() -> list[FsProject]:
    return [_project(p.parent.parent.name) for p in sorted(PROJECTS.glob("*/takes/manifest.jsonl"))]


def cmd_eval_gate(a: argparse.Namespace) -> None:
    _eval([_project(n) for n in a.projects] if a.projects else _labelled_projects(), judge=not a.no_judge)


def _lake() -> Lake:
    """LAKE_URI from the environment or lake.env (s3://<bucket> on MinIO, R2 or S3), else the local lake/ folder."""

    from nonsensical_studio.adapters.lake.delta_lance_lake import DeltaLanceLake

    env = Path.home() / ".config" / "nonsensical-studio" / "lake.env"  # outside the repo, mode 600
    if env.exists():
        for line in env.read_text().splitlines():
            key, eq, value = line.partition("=")
            if eq and key.strip() and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    return DeltaLanceLake(os.environ.get("LAKE_URI", str(ROOT / "lake")))


def cmd_lake(a: argparse.Namespace) -> None:
    """raw files -> bronze (SCD2) -> processed files -> feature store (SCD1). See docs/data-lake.md."""
    import time

    from nonsensical_studio.adapters.lake.feature_groups import opencv_version, registry
    from nonsensical_studio.adapters.lake.media_codec import FfmpegPillowCodec
    from nonsensical_studio.application.lake.build_lake import build_lake, retire_and_purge

    lake, now = _lake(), time.strftime("%Y-%m-%dT%H:%M:%S")
    if a.retire:
        for line in retire_and_purge(lake, a.retire, a.reason, now):
            print(line)
        return
    lessons = _lessons()
    judge_lessons = [x["id"] for x in lessons if "judge" in x["roles"]]
    template = prompt_file("judge.md").read_text()
    from nonsensical_studio.domain.llm.context import version

    groups = registry(llm_model(), version(template), judge_lessons, opencv_version())
    from nonsensical_studio.adapters.lake.git_history import motion_prompt_versions

    projects = sorted(p for p in PROJECTS.iterdir() if p.is_dir())
    history = {p.name: motion_prompt_versions(ROOT, p.name) for p in projects}
    codec = FfmpegPillowCodec()
    from nonsensical_studio.adapters.lake.clip_embedder import embed_batch

    embed = None if a.no_embed else embed_batch
    for line in build_lake(
        ROOT, prompt_files(), projects, lake, codec, groups, lessons, now, a.projects or None, history, embed
    ):
        print(line)


def cmd_lake_then_exit(a: argparse.Namespace) -> None:
    cmd_lake(a)
    _exit_now()


def _exit_now() -> None:
    """Arrow's thread pool can deadlock at interpreter exit after delta-rs and Lance ran (seen 2026-12-10, the
    process sat at 0% CPU in ThreadPool::Shutdown). Every write is committed before this, so leave directly."""

    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def cmd_lake_ui(a: argparse.Namespace) -> None:
    """Explore the lake: catalog, SQL with BM25/ANN/hybrid search, media and an Inspector per row (localhost only)."""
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
    app = create_app(engine, query_files(), PROJECTS, ROOT)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


def _still_labels(root: Path) -> list[dict[str, Any]]:
    """Owner labels on stills, newest last. Each keeps a copy of the labelled picture (still_labels/<sha>.png), so a
    label stays with the image it was given for even after the shot's still is replaced."""
    path = root / "still_labels.jsonl"
    events = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    latest = {e["sha"]: e for e in events if e.get("sha")}
    return list(latest.values())


def _rank_tries(repo: FsProject, subject: str, reference: Path) -> None:
    """Best-of-N on identity: score every try made from the current prompt (it has a .prompt.txt) against the
    reference still and list them best first per shot. Pick by eye among the top ones, then
    `just pick <topic> <shot> <seed>`."""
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
    """Same animal in every still? Score each still's subject against the reference still, with a threshold
    learned from the owner's still labels in every project. Label with --label N wrong_subject|good "note"."""
    import hashlib

    from nonsensical_studio.adapters.stills.still_identity import still_identity
    from nonsensical_studio.domain.stills.still_identity import flagged, learn_threshold
    from nonsensical_studio.domain.stills.subject import reference_shot

    repo = _project(a.project)
    if a.label:
        shot, category, *note = a.label
        still = repo.shot_path(int(shot)) if not a.image else Path(a.image)
        sha = hashlib.sha1(still.read_bytes()).hexdigest()[:12]
        kept = repo.root / "still_labels" / f"{sha}.png"
        kept.parent.mkdir(exist_ok=True)
        shutil.copy(still, kept)
        lines = split_sentences(repo.load_script().narration)
        line = lines[int(shot) - 1] if 0 < int(shot) <= len(lines) else ""
        event = {"shot": int(shot), "sha": sha, "category": category, "note": " ".join(note), "by": "human",
                 "line": line, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}  # fmt: skip
        with (repo.root / "still_labels.jsonl").open("a") as f:
            f.write(json.dumps(event) + "\n")
        print(f"still {int(shot):02d} labelled {category}")
        return
    subject = (repo.root / "subject.txt").read_text().strip()
    if a.tries:
        _rank_tries(repo, subject, _reference(repo, a.reference))
        return
    stills = sorted(repo.root.glob("shots/[0-9][0-9].png"))
    # identity is learned only from same-subject labels; other still labels (period_wrong, ...) feed the still judge
    labels = [e for e in _still_labels(repo.root) if e["category"] in ("wrong_subject", "good")]
    labelled = [repo.root / "still_labels" / f"{e['sha']}.png" for e in labels]
    reference = _reference(repo, a.reference)
    scores = still_identity(subject, reference, stills + labelled)
    identity = {int(p.stem): scores[p] for p in stills}
    (repo.root / "still_identity.json").write_text(json.dumps(identity, indent=1) + "\n")
    by_sha = {e["sha"]: scores[repo.root / "still_labels" / f"{e['sha']}.png"] for e in labels}
    pairs = [(v, e["category"]) for e in labels if (v := by_sha[e["sha"]]) is not None]
    threshold = learn_threshold(pairs)
    print(f"threshold {threshold} (learned from {len(pairs)} labelled stills, against {reference.name})")
    for shot, v in sorted(identity.items()):
        print(f"  {shot:02d}  {v if v is not None else 'not found'}")
    for e in labels:
        v = by_sha[e["sha"]]
        ok = (v is None or v < threshold) == (e["category"] == "wrong_subject")
        print(f"  label still {e['shot']:02d} ({e['sha']}) {e['category']}: identity {v} -> {'ok' if ok else 'WRONG'}")
    bad = flagged(identity, threshold, reference_shot(a.reference))
    ref_arg = a.reference or "refs/subject.png"
    print(
        f"different subject in stills {bad}: edit them with `just edit {a.project} N --reference {ref_arg}`"
        if bad
        else "same subject in every still"
    )


def cmd_review(a: argparse.Namespace) -> None:
    """Owner review note -> label on the take that was on screen (eval set + training data)."""
    from nonsensical_studio.domain.animation.review import parse_time, shot_at
    from nonsensical_studio.domain.animation.takes import latest

    repo = _project(a.project)
    when, _, note = a.note.partition(" ")
    shot = a.shot or shot_at(parse_time(when), plan_timeline(repo, duration, animated=True))
    picked = [t for t in latest(repo.take_events()).values() if t.get("shot") == shot and t.get("picked")]
    if not picked:
        raise SystemExit(f"shot {shot:02d} has no picked take in takes/manifest.jsonl")
    event = {"event": "label", "clip": picked[-1]["clip"], "shot": shot, "category": a.category}
    event |= {"keep": a.keep} if a.keep else {}
    repo.append_take_event(event | {"note": a.note, "by": "human"})
    print(f"shot {shot:02d} ({Path(picked[-1]['clip']).name}) labelled {a.category}: {note}")


def cmd_think(a: argparse.Namespace) -> None:
    """The thinker proposes prompt, judge checks and still edits per shot -> shot_plans.json (approve, then copy
    the prompts and checks into animate.json)."""
    repo = _project(a.project)
    _require_era(repo)
    lines, prompts = split_sentences(repo.load_script().narration), repo.animation_prompts()
    thinker = _thinker(repo)
    out = repo.root / "shot_plans.json"
    plans = json.loads(out.read_text()) if out.exists() else {}
    for index in a.shots or range(1, len(lines) + 1):
        complaint = " ".join(a.complaint) if a.complaint else ""
        plan, risky = _plan(repo, thinker, index, lines[index - 1], prompts.get(index, ""), complaint)
        plans[str(index)] = plan
        out.write_text(json.dumps(plans, indent=1))
        print(f"shot {index:02d}: {json.dumps(plan, indent=1)}")
        if a.apply and risky:
            print(f"shot {index:02d}: still risky after re-planning, not applied (it plays as a still)")
        elif a.apply:
            _apply_plan(repo.root / "animate.json", index, plan)


def cmd_agent(a: argparse.Namespace) -> None:
    """The thinker runs each shot as an agent (owner, 2026-12-24): it checks and edits the still, plans the motion,
    animates and gates, choosing its next tool from the results, until the shot passes or the budget is spent.
    domain/agent/policy.py decides which tools it may call. Then render and thumbnail; the owner reviews once."""

    from nonsensical_studio.adapters.stills.edit_blend import blend_edit, still_sharpness
    from nonsensical_studio.adapters.stills.qwen_edit import QwenImageEdit
    from nonsensical_studio.adapters.stills.still_identity import still_identity
    from nonsensical_studio.application.agent.run_agent import Tool, run_shot
    from nonsensical_studio.application.animation.animate_shots import animate_shots, known_score
    from nonsensical_studio.application.stills.edit_shots import edit_shots
    from nonsensical_studio.application.stills.judge_stills import judge_stills
    from nonsensical_studio.domain.agent.policy import ShotState
    from nonsensical_studio.domain.animation.clip_quality import problems
    from nonsensical_studio.domain.animation.prompt_rules import drop_avoided
    from nonsensical_studio.domain.animation.takes import latest
    from nonsensical_studio.domain.stills.edit_blend import quality_drifted
    from nonsensical_studio.domain.stills.still_identity import DEFAULT_THRESHOLD
    from nonsensical_studio.domain.stills.subject import subject_edit, trait_questions, trusted, wrong_traits

    os.environ["LLM_KEEP_ALIVE"] = "0"  # one heavy model at a time: the thinker unloads before Wan or Qwen-Edit
    repo = _project(a.project)
    era = _require_era(repo)
    lines = split_sentences(repo.load_script().narration)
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
    editor = timed(QwenImageEdit(steps=8), "qwen-image-edit", "8step")
    profile = argparse.Namespace(profile=a.profile, steps=40, width=704, height=1280, guidance=5.0, cache=0.0)
    animator, frames = _animator(profile), _frames(repo)
    spec = json.loads((repo.root / "animate.json").read_text()) if (repo.root / "animate.json").exists() else {}
    log_path = ROOT / "logs" / f"{a.project}-agent.jsonl"
    log_path.parent.mkdir(exist_ok=True)

    def log(event: dict[str, Any]) -> None:
        print(f"shot {event['shot']:02d} {event['tool']}: {event['result'][:200]}")
        with log_path.open("a") as f:
            f.write(json.dumps(event | {"ts": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")

    blending = spec_traits.get("blend_edits", True)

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
        whole = repo.edit_path(shot, f"whole-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy(still, whole)
        share = blend_edit(subject, first, still)
        if share > 0.5:  # most of the picture changed: a new still, which becomes the original
            shutil.copy(whole, still)
            shutil.copy(still, first)
            return "a new picture, kept as the original; "
        return f"scene restored from the original still ({share:.0%} kept from the edit); "

    def check_still(st: ShotState, _: str) -> str:
        restored = restore_scene(st.shot)
        if restored:
            st.clip_ok = False  # the clip was made from the old still
        still = repo.shot_path(st.shot)
        _, v = judge_stills({st.shot: still}, lines, era, still_judge, repo.root / "still_verdicts.json")[st.shot]
        score = still_identity(subject, reference, [still])[still] if still != reference else 1.0
        wrong = wrong_traits(spec_traits, ask_traits(still, questions)) if questions else []
        seen = wrong_now.get(st.shot, [])  # edits restart from the run's still, so each one fixes every trait seen
        wrong_now[st.shot] = seen + [w for w in wrong if w not in seen]
        # with traits, they decide the subject: the likeness score mostly sees colour (it passed the wrong dog)
        same = not wrong if questions else score is not None and score >= threshold
        kept = bool(st.keep)  # the owner reviewed this shot and kept parts: their eye outranks the judge's on the scene
        st.still_ok = (v.passed or kept) and same
        subject_text = ("subject traits wrong: " + "; ".join(wrong)) if wrong else "subject traits ok"
        low = "" if questions or same else f" (below {threshold}: another-looking subject)"
        judged = "passes" if v.passed else ("reported only, owner kept this scene: " if kept else "fails: ") + v.reasons
        return f"{restored}judge {judged}; {subject_text if questions else 'no traits'}; likeness {score}{low}"

    def edit_still(st: ShotState, instruction: str) -> str:
        if wrong_now.get(st.shot):  # a subject fix is built from the traits, not from free text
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
        built = " with the subject edit built from the traits" if wrong_now.get(st.shot) else ""
        blended = ""
        if blending:  # the scene stays at its original still's quality
            shutil.copy(repo.shot_path(st.shot), repo.edit_path(st.shot, f"agent-edit{seed}-full"))
            share = blend_edit(subject, origin(st.shot), repo.shot_path(st.shot))
            blended = f", blended into the original ({share:.0%} from the edit)"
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
        first = st.motion_seed or 1
        report = animate_shots(repo, animator, scorer, [st.shot], a.candidates, frames, None, a.profile, first)
        st.clip_ok = any("using seed" in r for r in report)
        return " | ".join(r.split(": ", 1)[-1] for r in report)

    def clip_ok(shot: int) -> bool:
        """The shot's picked clip passes today's gate, against today's still, and no owner label asks to fix it."""
        picked = [t for t in latest(repo.take_events()).values() if t.get("shot") == shot and t.get("picked")]
        if not picked or not repo.clip_path(shot).exists():
            return False
        if repo.clip_path(shot).stat().st_mtime < repo.shot_path(shot).stat().st_mtime:
            return False  # the still changed after the clip was made: a cached score was against the old still
        take = picked[-1]
        if take.get("label") not in (None, "good"):
            return False
        score = known_score(take) or scorer.score(repo.clip_path(shot), repo.shot_path(shot))
        return not problems(score, repo.animation_gates().get(shot))

    def decide(st: ShotState, tools: dict[str, str]) -> dict[str, Any]:
        choice: dict[str, Any] = thinker.step(repo.shot_path(st.shot), st, tools, traits)
        return choice

    tools: dict[str, Tool] = {
        "check_still": check_still, "edit_still": edit_still, "plan_motion": plan_motion, "animate": animate
    }  # fmt: skip
    open_shots = []
    for shot in a.shots or range(1, len(lines) + 1):
        entry = spec.get(str(shot))
        keep = entry.get("keep", []) if isinstance(entry, dict) else []
        planned = shot in repo.animation_prompts()
        state = ShotState(shot, lines[shot - 1], keep, planned=planned, clip_ok=planned and clip_ok(shot))
        picked = [t for t in latest(repo.take_events()).values() if t.get("shot") == shot and t.get("picked")]
        if picked and "motion" in picked[-1].get("keep", []):  # owner: keep this take's motion, fix the rest
            state.motion_seed = int(picked[-1].get("seed", 1))
            state.keep.append(f"the motion of the current clip (same prompt, seed {state.motion_seed})")
        outcome = run_shot(state, decide, tools, log)
        print(f"shot {shot:02d}: {outcome}")
        if outcome != "finished":
            open_shots.append(f"- shot {shot:02d}: {outcome}\n" + "\n".join(f"  {h}" for h in state.history))
    report = ROOT / "logs" / f"{a.project}-open.md"
    report.write_text("# Shots the agent left open\n\n" + ("\n".join(open_shots) or "None.") + "\n")
    cmd_render(argparse.Namespace(project=a.project, animated=True, allow_stills=True))
    cmd_thumbnail(argparse.Namespace(project=a.project, lines=None))
    print(f"open shots: {len(open_shots)} (see {report}); every step: {log_path}")


def cmd_eval_agent(a: argparse.Namespace) -> None:
    """Does the thinker pick a right next tool in known situations (knowledge/agent_cases.yaml)? Logs the score per
    thinker version to logs/agent_scores.jsonl; it must not fall before a release."""
    import yaml

    from nonsensical_studio.adapters.llm.llm import model
    from nonsensical_studio.application.agent.eval_agent import eval_agent

    path = ROOT / "knowledge" / "agent_cases.yaml"
    if not path.exists():
        raise SystemExit(f"no {path}: see docs/architecture.md, 'The agent', for the case format")
    cases = yaml.safe_load(path.read_text()) or []
    thinkers: dict[str, Any] = {}

    def decide(state: Any, tools: dict[str, str], case: dict[str, Any]) -> dict[str, Any]:
        repo = _project(case["project"])
        thinker = thinkers.setdefault(case["project"], _thinker(repo))
        still = repo.root / case["still"] if case.get("still") else repo.shot_path(state.shot)
        choice: dict[str, Any] = thinker.step(still, state, tools, _subject_rules(repo))
        return choice

    rows, score = eval_agent(cases, decide)
    for r in rows:
        print(f"{'ok  ' if r['ok'] else 'MISS'} {r['id']}: picked {r['picked']} (expect {'/'.join(r['expect'])})"
              f" {r['instruction'][:120]}")  # fmt: skip
    print(f"agent: {sum(r['ok'] for r in rows)}/{len(rows)} right ({score:.0%})")
    from nonsensical_studio.models.lake.contracts import AgentScore

    line = {"model": model(), "score": score, "cases": len(rows), "misses": [r["id"] for r in rows if not r["ok"]],
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}  # fmt: skip
    append_jsonl(ROOT / "logs" / "agent_scores.jsonl", [line], AgentScore)


def _thinker(repo: FsProject) -> Any:
    from nonsensical_studio.adapters.llm.thinker import Thinker
    from nonsensical_studio.domain.llm.context import role_rules

    lessons = _lessons()
    return Thinker(ROOT / "CLAUDE.md", judge_notes(repo.root), role_rules(lessons, "thinker"))


def _plan(repo: FsProject, thinker: Any, index: int, line: str, current: str, complaint: str) -> tuple[dict, list]:
    """The thinker's plan for one shot, past the prompt lint: drop the risky clause, or plan again with the reason.
    Returns the plan and what is still risky in it (empty = safe to animate)."""
    from nonsensical_studio.domain.animation.prompt_rules import blocking, drop_risky_clauses

    plan = thinker.plan(repo.shot_path(index), line, current, complaint)
    if risky := blocking(plan["prompt"], _headless(repo)):  # a lesson from an earlier run says it will fail
        print(f"shot {index:02d}: the prompt lint says: {'; '.join(risky)}")
        if safe := drop_risky_clauses(plan["prompt"], _headless(repo)):
            plan["prompt"] = safe  # keep the plan, drop only the risky clause
        else:
            avoid = f"Your last prompt was rejected, do not reuse it: {plan['prompt']} Reason: {' '.join(risky)}"
            plan = thinker.plan(repo.shot_path(index), line, current, avoid)
        risky = blocking(plan["prompt"], _headless(repo))
    return plan, risky


def _apply_plan(path: Path, shot: int, plan: dict[str, Any]) -> None:
    """Write the thinker's prompt and checks into animate.json, keeping the shot's other keys. Not its gate: the
    open thinker copies the prompt's example gate onto every shot, which loosens the frozen and regrowth checks."""
    shots = json.loads(path.read_text()) if path.exists() else {}
    old = shots.get(str(shot))
    entry: dict[str, Any] = old if isinstance(old, dict) else {}
    entry.update({k: plan[k] for k in ("prompt", "checks") if plan.get(k)})
    shots[str(shot)] = entry
    animate_spec(shots, str(path))
    path.write_text(json.dumps(shots, indent=1) + "\n")
    if plan.get("still_edit"):
        print(f"  shot {shot:02d}: the thinker suggests a still edit, not applied: {plan['still_edit']}")


def cmd_pick(a: argparse.Namespace) -> None:
    repo = _project(a.project)
    _pick(repo, a.shot, repo.try_path(a.shot, a.seed))


def _pick(repo: FsProject, shot: int, src: Path) -> None:
    from nonsensical_studio.application.stills.edit_shots import keep

    dst = repo.shot_path(shot)
    if dst.exists():  # never lost: the replaced still moves to edits/ with a timestamp
        aside = repo.edit_path(shot, "replaced")
        aside.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(dst, aside)
        keep(aside)
    shutil.copy(src, dst)
    print(f"shot {shot:02d} <- {src.name}")


def _warn_mismatches(repo: FsProject) -> None:
    odd = caption_mismatches(repo.load_words(), repo.load_script().narration, repo.caption_fixes())
    if odd:
        print(f"CHECK CAPTIONS: not in the script {odd} -> add spellings to fixes.json", file=sys.stderr)


def cmd_plan(a: argparse.Namespace) -> None:
    repo = _project(a.project)
    t = plan_timeline(repo, duration)
    for k, (shot, sentence) in enumerate(zip(t.shots, split_sentences(repo.load_script().narration), strict=True)):
        print(f"shot {k + 1:02d} @ {shot.start:5.2f}s  {shot.motion.value:<13} {sentence}")
    print(f"end {t.duration:.2f}s | hook {t.hook}")
    _warn_mismatches(repo)
    _warn_packaging(repo, t)


def _warn_packaging(repo: FsProject, t: Any) -> None:
    """Opening, length, title and description lint (domain/script/packaging.py, owner's vidIQ review 2026-12-13)."""
    from nonsensical_studio.domain.script import packaging

    sentences = split_sentences(repo.load_script().narration)
    starts = [(text, shot.start) for shot, text in zip(t.shots, sentences, strict=False)]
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


def cmd_reorder(a: argparse.Namespace) -> None:
    """Re-order (and drop) shots: stills, tries, still prompts, animate.json, shot plans, still identity and
    picked clips move to their new numbers. Everything is first copied to edits/reorder-<time>/; takes and the
    manifest are never moved (they stay history under their old numbers; new frames make new takes anyway)."""
    from nonsensical_studio.domain.render.shots import reorder_map

    repo = _project(a.project)
    root = repo.root
    prompts = (root / "prompts.txt").read_text().splitlines()
    mapping = reorder_map(a.order, len([p for p in prompts if p.strip()]))
    backup = root / "edits" / f"reorder-{time.strftime('%Y%m%d-%H%M%S')}"
    names = ["prompts.txt", "animate.json", "shot_plans.json", "still_identity.json", "narration.txt"]
    for d in ["shots", "tries", "clips"]:
        shutil.copytree(root / d, backup / d) if (root / d).exists() else None
    for n in names:
        if (root / n).exists():
            shutil.copy(root / n, backup / n)
    (backup / "map.json").write_text(json.dumps({"new_from_old": mapping}, indent=1))

    def moved(folder: str, pattern: str) -> None:  # old NN files -> new numbers, from the backup copy
        for old_file in sorted((backup / folder).glob(pattern)):
            (root / folder / old_file.name).unlink()
        for new, old in mapping.items():
            for f in sorted((backup / folder).glob(pattern.replace("??", f"{old:02d}"))):
                shutil.copy(f, root / folder / f.name.replace(f"{old:02d}", f"{new:02d}", 1))

    moved("shots", "??*.png")  # the current still and its dated earlier versions
    moved("tries", "??-*")  # pictures and their .prompt.txt sidecars
    if (backup / "clips").exists():
        moved("clips", "??.mp4")
    lines = [p for p in prompts if p.strip()]
    (root / "prompts.txt").write_text("\n".join(lines[old - 1] for old in mapping.values()) + "\n")
    for n in ["animate.json", "shot_plans.json", "still_identity.json"]:
        if (root / n).exists():
            d = json.loads((root / n).read_text())
            back = {old: new for new, old in mapping.items()}
            out = {str(back[int(k)]): v for k, v in d.items() if k.isdigit() and int(k) in back}
            (root / n).write_text(json.dumps(out, indent=1))
    print(f"re-ordered {len(mapping)} shots (new <- old: {mapping}); backup in {backup}")


def cmd_render(a: argparse.Namespace) -> None:
    repo = _project(a.project)
    _warn_mismatches(repo)
    timeline = plan_timeline(repo, duration)
    _warn_packaging(repo, timeline)
    if overlaps := caption_overlaps(timeline.captions):
        print(f"CHECK CAPTIONS: on screen together {overlaps}", file=sys.stderr)
    if a.animated:
        from nonsensical_studio.domain.animation.coverage import still_shots

        stills = still_shots(plan_timeline(repo, duration, animated=True).shots, repo.intentional_stills())
        if stills:
            print(f"coverage: shots {stills} would play as stills (animate them, or mark them "
                  '"intentional_still": true in animate.json)', file=sys.stderr)  # fmt: skip
            if not a.allow_stills:
                raise SystemExit("coverage gate: red (pass --allow-stills for a review draft)")
    render_video(repo, duration, timed(ffmpeg_render, "ffmpeg"), a.animated)
    print(f"wrote {repo.animated_video_path() if a.animated else repo.video_path()}")


def cmd_music(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.audio.ace_step import (
        AceStepMusic,  # heavy, separate environment: only loaded when used
    )

    repo = _project(a.project)
    generate_music(repo, timed(AceStepMusic(), "ace-step"), duration, a.style, a.seed)
    print(f"wrote {repo.music_path()} (re-render to mix it in)")


def cmd_thumbnail(a: argparse.Namespace) -> None:
    repo = _project(a.project)
    make_thumbnail(repo, slab_thumbnail, a.lines or None)
    print(f"wrote {repo.thumbnail_path()}")


def cmd_make(a: argparse.Namespace) -> None:
    repo = _project(a.project)
    make_short(
        repo,
        timed(ChatterboxVoice(), "chatterbox"),
        timed(WhisperTranscriber(), "whisper"),
        timed(FluxSchnell(), "flux-schnell"),
        duration,
        timed(ffmpeg_render, "ffmpeg"),
        slab_thumbnail,
    )
    if a.mode == "image":
        print(f"ready for review (text -> image): {repo.video_path()} and {repo.thumbnail_path()}")
        return
    # text -> image -> video: animate every shot in animate.json (best of N, gate + judge), then render the clips.
    # A shot without a usable clip falls back to its still with the push-in, so the short is always complete.
    if not repo.animation_prompts():
        raise SystemExit(
            f"--mode video needs motion prompts in {a.project}/animate.json (`just think {a.project} <shots>`)"
        )
    cmd_animate(a.parser.parse_args(["animate", a.project, *shlex.split(a.animate_args)]))
    render_video(repo, duration, timed(ffmpeg_render, "ffmpeg"), True)
    print(f"ready for review (text -> image -> video): {repo.animated_video_path()} and {repo.thumbnail_path()}")


def cmd_research(a: argparse.Namespace) -> None:
    from nonsensical_studio.adapters.llm.topic_ideas import TopicIdeas

    playbook = RESEARCH / "playbook.md"
    ideas = TopicIdeas(playbook.read_text() if playbook.exists() else "", benchmark_digest(JsonBenchmarks(RESEARCH)))
    ranked = research_topics(
        ideas,
        WikipediaPageviews(),
        JsonBacklog(RESEARCH),
        a.niche,
        a.count,
        trends=GoogleTrends(RESEARCH),
    )
    _print_ranked(ranked)


def cmd_benchmark(a: argparse.Namespace) -> None:
    store = JsonBenchmarks(RESEARCH)
    from nonsensical_studio.adapters.research.ytdlp_benchmarks import YtdlpBenchmarks

    summaries = refresh_benchmarks(YtdlpBenchmarks(), store) if a.refresh else []
    if not a.refresh:
        from nonsensical_studio.domain.research.benchmarks import summarise

        summaries = [summarise(c.handle, store.load(c.handle)) for c in store.channels()]
    for s in summaries:
        print(
            f"{s.handle}: {s.videos} shorts | median {s.median_views / 1e6:.1f}M views | median {s.median_seconds}s"
            f" | CAPS-word titles {s.caps_word_share:.0%}"
        )
        for title in s.top_titles:
            print(f"    {title}")


def cmd_topics(a: argparse.Namespace) -> None:
    path = RESEARCH / "topics.json"
    if not path.exists():
        sys.exit("no backlog yet: run `just research`")
    for i, item in enumerate(json.loads(path.read_text())[: a.top], start=1):
        flag = f"  [rejected: {item['rejected']}]" if item["rejected"] else ""
        print(f"{i:2d}. {item['score']:+.2f}  {item['topic']['title']}{flag}")
        print(f"      hook: {item['topic']['hook_line']}  | {', '.join(item['reasons'][:3])}")


BENCH_PROMPT = "A brown and white rooster standing on a fence post at sunrise, farmyard behind"
BENCH_TEXT = "In 1945, a chicken lost his head... and simply carried on. He even tried to crow."


def cmd_bench(a: argparse.Namespace) -> None:
    """Same inputs every run, so timings compare across optimisations (see the lake explorer's Jobs tab)."""
    out = LOGS / "bench"
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag
    if "flux" in a.models:
        flux = timed(FluxSchnell(), "flux-schnell", tag)
        for seed in (1, 2, 3):
            flux.generate(BENCH_PROMPT, seed, out / f"flux-{seed}.png")
    if "voice" in a.models:
        timed(ChatterboxVoice(), "chatterbox", tag).synthesize(BENCH_TEXT, out / "voice.wav")
    if "whisper" in a.models:
        timed(WhisperTranscriber(), "whisper", tag).transcribe(out / "voice.wav")
    if "music" in a.models:
        from nonsensical_studio.adapters.audio.ace_step import AceStepMusic

        timed(AceStepMusic(), "ace-step", tag).generate("light playful brass march", 10.0, 1, out / "music.wav")
    print(f"bench done; see {LOGS / 'timings.jsonl'} or the lake explorer's Jobs tab")


def cmd_wan_profile(a: argparse.Namespace) -> None:
    """Median seconds per phase and step, and swap, per Wan setting, from logs/wan_profile.jsonl."""
    from nonsensical_studio.adapters.animation.wan_animator import PROFILES
    from nonsensical_studio.domain.animation.wan_profile import summarise, table

    lines = PROFILES.read_text().splitlines() if PROFILES.exists() else []
    rows = [json.loads(line) for line in lines if line.strip()][-a.last :]
    print(table(summarise(rows)) if rows else f"no profiles yet in {PROFILES}: animate a take first")


def cmd_used(a: argparse.Namespace) -> None:
    JsonBacklog(RESEARCH).mark_used(a.name)
    print(f"marked used: {a.name}")


def _print_ranked(ranked: list[ScoredTopic]) -> None:
    for i, s in enumerate(ranked, start=1):
        flag = f"  [rejected: {s.rejected}]" if s.rejected else ""
        print(f"{i:2d}. {s.score:+.2f}  {s.topic.title}{flag}")
        print(f"      hook: {s.topic.hook_line}  | {', '.join(s.reasons[:3])}")


def main() -> None:
    p = argparse.ArgumentParser(prog="studio")
    sub = p.add_subparsers(required=True)

    research = sub.add_parser("research", help="propose, measure and rank topics into research/topics.json")
    research.add_argument("--niche", default="absurd and surprising history")
    research.add_argument("--count", type=int, default=15)
    research.set_defaults(fn=cmd_research)
    bench = sub.add_parser("benchmark", help="what works on the channels we learn from (research/benchmarks.json)")
    bench.add_argument("--refresh", action="store_true", help="read their latest Shorts (yt-dlp, metadata)")
    bench.set_defaults(fn=cmd_benchmark)
    topics = sub.add_parser("topics", help="show the ranked backlog")
    topics.add_argument("--top", type=int, default=10)
    topics.set_defaults(fn=cmd_topics)
    used = sub.add_parser("used", help="mark a topic as made")
    used.add_argument("name")
    used.set_defaults(fn=cmd_used)

    def add(name: str, fn: Callable[[argparse.Namespace], None], help_: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("project")
        sp.set_defaults(fn=fn)
        return sp

    add("new", cmd_new, "scaffold a project folder")
    add("voice", cmd_voice, "narration + word timings")
    era = add("era", cmd_era, "research the story's era (people, looks, places, dress, events) -> era.json")
    era.add_argument("--topic", default="", help="the story in words (default: the project name)")
    era.add_argument("--wikipedia", default="", help="exact Wikipedia article title (default: the topic)")
    era.add_argument("--check", action="store_true", help="only validate era.json and its line links")
    era.add_argument("--lines", action="store_true", help="re-tie a rewritten script's lines to the dossier's events")
    ro = add("reorder", cmd_reorder, "re-order or drop shots (stills, tries, prompts, animate.json); backs up first")
    ro.add_argument("order", type=int, nargs="+", help="old shot numbers in their new order, e.g. 3 1 2 5 6")
    js = add("judge-stills", cmd_judge_stills, "judge stills vs their line + era dossier; eval on owner labels")
    js.add_argument("shots", type=int, nargs="*")
    js.add_argument("--labels", action="store_true", help="also judge every owner-labelled still and score the judge")
    js.add_argument("--tries", action="store_true", help="judge and rank every try of the shots instead")
    js.add_argument("--pick", action="store_true", help="with --tries: use the best picture as each shot's still")
    md = sub.add_parser("models", help="model weights in our S3 bucket (VersityGW): store from the HF cache, list")
    md.add_argument("action", choices=("store", "list"))
    md.add_argument("repo_ids", nargs="*")
    md.add_argument("--licence", default="", help="the model card's licence id, e.g. apache-2.0")
    md.set_defaults(fn=cmd_models)
    fx = add("fix-stills", cmd_fix_stills, "judge -> Qwen edit from the judge's findings -> judge again")
    fx.add_argument("shots", type=int, nargs="+")
    fx.add_argument("--rounds", type=int, default=2)
    fx.add_argument("--reference", default="", help="shot number or picture of the subject (default refs/subject.png)")
    fx.add_argument("--steps", type=int, default=8)
    fx.add_argument("--seed", type=int, default=1)
    shots = add("shots", cmd_shots, "generate pictures")
    shots.add_argument("--hook-tries", type=int, default=3, help="versions of the opening shot to pick from")
    shots.add_argument("--only", type=int, nargs="+", help="shot numbers to make alternatives for")
    shots.add_argument("--tries", type=int, default=2, help="alternatives per shot with --only")
    edit = add("edit", cmd_edit, "edit shots in place with Qwen-Image-Edit (keeps originals in edits/)")
    edit.add_argument("shots", type=int, nargs="+")
    edit.add_argument("--steps", type=int, default=8, help="4 or 8: Lightning LoRA; 20: slow, most faithful")
    edit.add_argument("--instruction", help="defaults to the project's edit_prompt.txt")
    edit.add_argument("--seed", type=int, default=1, help="try another seed if an edit removes too much")
    edit.add_argument("--from-current", action="store_true", help="edit the current still, not the original")
    edit.add_argument(
        "--reference", nargs="*", default=[], help="shot numbers or picture files passed as extra pictures"
    )
    pick = add("pick", cmd_pick, "use an alternative as the shot")
    pick.add_argument("shot", type=int)
    pick.add_argument("seed", type=int)
    add("plan", cmd_plan, "print when each shot starts")
    render = add("render", cmd_render, "render short.mp4")
    render.add_argument("--animated", action="store_true", help="use clips/NN.mp4 -> short-animated.mp4")
    render.add_argument("--allow-stills", action="store_true", help="render a draft even if the coverage gate is red")
    animate = add("animate", cmd_animate, "animate shots from animate.json with Wan 2.2 -> clips/NN.mp4")
    animate.add_argument("shots", type=int, nargs="*")
    animate.add_argument("--steps", type=int, default=40)
    animate.add_argument("--width", type=int, default=704, help="native 704x1280; the worker frees the text encoder")
    animate.add_argument("--height", type=int, default=1280)
    animate.add_argument("--candidates", type=int, default=3, help="clips per shot; the best usable one is kept")
    animate.add_argument("--guidance", type=float, default=5.0)
    animate.add_argument("--cache", type=float, default=0.0, help="FirstBlockCache threshold (0 = off, try 0.05)")
    animate.add_argument("--profile", choices=sorted(ANIMATE_PROFILES), help="model profile (config.ANIMATE_PROFILES)")
    animate.add_argument("--force", action="store_true", help="animate despite prompt-lint warnings")
    animate.add_argument("--no-eval", action="store_true", help="skip the eval-gate check before animating")
    animate.add_argument("--no-judge", action="store_true", help="metrics only, no vision judge")
    agent = add("agent", cmd_agent, "the thinker runs each shot as an agent until it passes, then render")
    agent.add_argument("shots", type=int, nargs="*")
    agent.add_argument("--profile", default="a14b-576", choices=sorted(ANIMATE_PROFILES))
    agent.add_argument("--candidates", type=int, default=2, help="takes per animate call")
    review = add("review", cmd_review, "label the take on screen at a time: review <p> '0:31 nothing moves' -c frozen")
    review.add_argument("note", help="'m:ss what is wrong' (time of the animated short)")
    review.add_argument("-c", "--category", required=True, choices=CATEGORIES)
    review.add_argument("--shot", type=int, help="label this shot instead of the one at the time")
    review.add_argument("--keep", nargs="+", choices=ASPECTS, help="what is good in this take and must stay")
    stills = add("stills-check", cmd_stills_check, "same subject in every still? (identity to a reference still)")
    stills.add_argument("--reference", default="", help="shot number or picture (default refs/subject.png)")
    stills.add_argument("--image", help="with --label: label this picture instead of the shot's current still")
    stills.add_argument("--tries", action="store_true", help="rank the current tries of every shot by identity")
    stills.add_argument("--label", nargs="+", help='N wrong_subject|good "note": the owner\'s label on a still')
    think = add("think", cmd_think, "plan motion prompts, judge checks and still edits -> shot_plans.json")
    think.add_argument("shots", type=int, nargs="*", help="default: every shot")
    think.add_argument("--apply", action="store_true", help="also write each plan's prompt and checks to animate.json")
    think.add_argument("--complaint", nargs="*", help="what was wrong with the last take")
    music = add("music", cmd_music, "generate a background music bed (music/bed.wav)")
    music.add_argument("style", help='e.g. "1940s military march, snare and brass, light, warm"')
    music.add_argument("--seed", type=int, default=1)
    thumb = add("thumbnail", cmd_thumbnail, "render thumbnail.png")
    thumb.add_argument("lines", nargs="*", help="title lines (default: hook.txt)")
    make = add("make", cmd_make, "voice + shots + render + thumbnail (+ animate with --mode video)")
    modes = "image: text -> image (stills with push-in); video: text -> image -> video (Wan 2.2)"
    make.add_argument("--mode", choices=("image", "video"), default="image", help=modes)
    make.add_argument(
        "--animate-args",
        default="--cache 0.05",
        help='passed to animate, with =: --animate-args="--cache 0.05 --candidates 3"',
    )
    wp = sub.add_parser(
        "wan-profile", help="median seconds per phase and swap per Wan setting (logs/wan_profile.jsonl)"
    )
    wp.add_argument("--last", type=int, default=200, help="only the last N takes")
    wp.set_defaults(fn=cmd_wan_profile)
    bench = sub.add_parser("bench", help="time each model on fixed inputs (logs/timings.jsonl)")
    bench.add_argument("models", nargs="*", default=["flux", "voice", "whisper", "music"])
    bench.add_argument("--tag", default="baseline", help="label for this run, e.g. baseline or flux-worker")
    bench.set_defaults(fn=cmd_bench)
    sub.add_parser("eval-agent", help="does the thinker pick a right tool in known situations?").set_defaults(
        fn=cmd_eval_agent
    )
    ev = sub.add_parser("eval-gate", help="re-check gate + judge on every labelled take -> docs/gate-results.md")
    ev.add_argument("projects", nargs="*")
    ev.add_argument("--no-judge", action="store_true")
    ev.set_defaults(fn=cmd_eval_gate)
    lk = sub.add_parser("lake", help="build the data lake: bronze (SCD2) + feature store (SCD1); docs/data-lake.md")
    lk.add_argument("projects", nargs="*")
    lk.add_argument("--retire", nargs="+", metavar="MEDIA_ID", help="mark live=False and delete the stored bytes")
    lk.add_argument("--reason", default="owner", help="why, kept in bronze history")
    lk.add_argument("--no-embed", action="store_true", help="skip CLIP embeddings (e.g. while Wan is running)")
    lk.set_defaults(fn=cmd_lake_then_exit)
    ui = sub.add_parser("lake-ui", help="explore the lake in the browser: SQL, BM25, ANN, media (localhost)")
    ui.add_argument("--port", type=int, default=8766)
    ui.add_argument("--no-open", action="store_true")
    ui.set_defaults(fn=cmd_lake_ui)

    args = p.parse_args()
    args.parser = p  # make --mode video re-parses its animate step
    args.fn(args)


if __name__ == "__main__":
    main()
