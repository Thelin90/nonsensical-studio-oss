"""Animate shots: best-of-N takes per shot, through the metric gate and then the judge."""

import shutil
from dataclasses import asdict, fields
from typing import Any

from nonsensical_studio.domain.animation.clip_quality import best, problems, quality
from nonsensical_studio.domain.animation.takes import latest, take_key
from nonsensical_studio.models.animation.clip_score import ClipScore
from nonsensical_studio.models.animation.verdict import Verdict
from nonsensical_studio.ports.animation.clip_judge import ClipJudge
from nonsensical_studio.ports.animation.clip_scorer import ClipScorer
from nonsensical_studio.ports.animation.video_animator import VideoAnimator
from nonsensical_studio.ports.project.project_repository import ProjectRepository


def known_score(record: dict[str, Any] | None) -> ClipScore | None:
    """Scores already in the manifest, if they include every metric the gate uses today."""
    stored = (record or {}).get("scores") or {}
    names = {f.name for f in fields(ClipScore)}
    return ClipScore(**{k: stored[k] for k in names}) if names <= stored.keys() else None


def known_verdict(record: dict[str, Any] | None, checks: list[str], version: str = "") -> Verdict | None:
    """A judge verdict already in the manifest, if the same judge version answered the same checks."""
    stored = (record or {}).get("judge")
    if not stored or stored.get("checks", []) != checks or stored.get("version", "") != version:
        return None
    return Verdict(stored["passed"], stored.get("categories", []), stored.get("reasons", ""))


def animate_shots(
    repo: ProjectRepository,
    animator: VideoAnimator,
    scorer: ClipScorer,
    shots: list[int] | None = None,
    candidates: int = 3,
    frames: dict[int, int] | None = None,
    judge: ClipJudge | None = None,
    profile: str = "",
) -> list[str]:
    """Make several takes per shot (seeds 1..N), gate them with metrics, then a judge, keep the best as clips/NN.mp4.

    Every take is kept in takes/NN/ and logged in the manifest, good or bad: they are the eval set and future
    training data. Takes are keyed by prompt + still + length, so changing the prompt makes new takes.
    A shot where every take fails keeps its still.
    frames: clip length per shot (see domain.render.transitions.frames_for); shots not listed get 49.
    """
    prompts, checks, gates = repo.animation_prompts(), repo.animation_checks(), repo.animation_gates()
    report = []
    for index in shots or sorted(prompts):
        if index not in prompts:
            raise ValueError(f"shot {index} has no animation prompt in animate.json")
        source, length = repo.shot_path(index), (frames or {}).get(index, 49)
        still = source.read_bytes() if source.exists() else source.name.encode()
        key, shot_checks = take_key(prompts[index], still, length, profile), checks.get(index, [])
        records = latest(repo.take_events())
        scores, paths, verdicts = [], [], []
        for seed in range(1, candidates + 1):
            out = repo.take_path(index, key, seed)
            record = records.get(str(out))
            if not out.exists():  # resumable: finished takes are kept
                animator.animate(source, prompts[index], seed, out, length)
            score = known_score(record) or scorer.score(out, source)
            found = problems(score, gates.get(index))
            verdict = None
            if judge and not found:  # the judge only looks at takes the cheap metrics let through
                verdict = known_verdict(record, shot_checks, judge.version) or judge.judge(out, source, shot_checks)
            event: dict[str, Any] = {"event": "take", "clip": str(out), "shot": index, "seed": seed, "key": key}
            if profile:
                event["profile"] = profile
            event |= {"prompt": prompts[index], "frames": length, "scores": asdict(score), "problems": found}
            if verdict and judge:
                event["judge"] = {**asdict(verdict), "checks": shot_checks, "version": judge.version}
            repo.append_take_event(event)
            scores.append(score)
            paths.append(out)
            verdicts.append(verdict)
            if found:
                text = "; ".join(found)
            elif verdict and not verdict.passed:
                text = f"judge: {', '.join(verdict.categories)}: {verdict.reasons}"
            else:
                text = f"ok, quality {quality(score):.2f}"
            report.append(f"shot {index:02d} seed {seed}: {text}")
        allowed = [i for i, v in enumerate(verdicts) if v is None or v.passed]
        pick_in_allowed = best([scores[i] for i in allowed], gates.get(index))
        clip = repo.clip_path(index)
        if pick_in_allowed is None:
            # never drop a clip someone picked (owner 2026-12-11): a failed run changes nothing in the short
            kept = "keeps the current clip" if clip.exists() else "keeps the still"
            report.append(f"shot {index:02d}: no usable take, {kept}")
        else:
            pick = allowed[pick_in_allowed]
            clip.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(paths[pick], clip)
            repo.append_take_event({"event": "pick", "clip": str(paths[pick]), "shot": index})
            report.append(f"shot {index:02d}: using seed {pick + 1} -> {clip}")
    return report
