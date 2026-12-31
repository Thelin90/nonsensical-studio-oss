"""Animate shots: best-of-N takes per shot, through the metric gate and then the judge."""

import shutil
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.animation.clip_quality import problems, quality
from nonsensical_studio.domain.animation.people import people_faults
from nonsensical_studio.domain.animation.takes import latest, take_key
from nonsensical_studio.models.animation.clip_score import ClipScore
from nonsensical_studio.models.animation.verdict import Verdict
from nonsensical_studio.ports import ClipJudge, ClipScorer, PeopleDetector, ProjectRepository, VideoAnimator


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


def people_check(detect: PeopleDetector | None, record: dict[str, Any] | None, clip: Path, still: Path) -> Any:
    """The people check's findings ({at, what}), reused from the manifest; None without a detector. Report only."""
    if detect is None or (known := (record or {}).get("people")) is not None:
        return known if detect else None
    try:
        seen = detect(clip, still)
    except RuntimeError as e:  # report only: a failed check never stops a take
        print(f"people check skipped: {str(e)[:200]}")
        return None
    return people_faults(seen["still"], seen["frames"], seen["times"])


def animate_shots(
    repo: ProjectRepository,
    animator: VideoAnimator,
    scorer: ClipScorer,
    shots: list[int] | None = None,
    candidates: int = 3,
    frames: dict[int, int] | None = None,
    judge: ClipJudge | None = None,
    profile: str = "",
    first_seed: int = 1,
    people: PeopleDetector | None = None,
) -> list[str]:
    """Make several takes per shot (seeds 1..N), gate them with metrics, then a judge, keep the best as clips/NN.mp4.

    Every take is kept in takes/NN/ and logged in the manifest, good or bad: they are the eval set and future
    training data. Takes are keyed by prompt + still + length, so changing the prompt makes new takes.
    A shot where every take fails keeps its still.
    frames: clip length per shot (see domain.render.transitions.frames_for); shots not listed get 49.
    first_seed: start from a known seed, e.g. the seed of a take whose motion the owner wants kept: the same seed and
    prompt on an edited still tends to move the same way.
    people: the people check, logged and reported, never blocking until it agrees with the owner's labels.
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
        seeds = list(range(first_seed, first_seed + candidates))
        paths = [repo.take_path(index, key, seed) for seed in seeds]
        scores, found, seen = [], [], []
        for seed, out in zip(seeds, paths, strict=True):
            if not out.exists():  # resumable: finished takes are kept
                animator.animate(source, prompts[index], seed, out, length)
            scores.append(known_score(records.get(str(out))) or scorer.score(out, source))
            found.append(problems(scores[-1], gates.get(index)))
            seen.append(people_check(people, records.get(str(out)), out, source))
        # the judge looks only at takes the cheap metrics let through, best first, and stops at the first it passes:
        # one vision call per shot instead of one per take
        verdicts: list[Verdict | None] = [None] * len(paths)
        pick = None
        for i in sorted((i for i, f in enumerate(found) if not f), key=lambda i: -quality(scores[i])):
            if judge:
                known = known_verdict(records.get(str(paths[i])), shot_checks, judge.version)
                verdicts[i] = known or judge.judge(paths[i], source, shot_checks)
            if (v := verdicts[i]) is None or v.passed:
                pick = i
                break
        for i, out in enumerate(paths):
            event: dict[str, Any] = {"event": "take", "clip": str(out), "shot": index, "seed": seeds[i], "key": key,
                                     **({"profile": profile} if profile else {}), "prompt": prompts[index],
                                     "frames": length, "scores": asdict(scores[i]), "problems": found[i],
                                     **({"people": seen[i]} if seen[i] is not None else {})}  # fmt: skip
            verdict = verdicts[i]
            if verdict and judge:
                event["judge"] = {**asdict(verdict), "checks": shot_checks, "version": judge.version}
            repo.append_take_event(event)
            if found[i]:
                text = "; ".join(found[i])
            elif verdict and not verdict.passed:
                text = f"judge: {', '.join(verdict.categories)}: {verdict.reasons}"
            elif verdict is None and judge and pick is not None and i != pick:
                text = f"ok on metrics, not judged (seed {seeds[pick]} passed first), quality {quality(scores[i]):.2f}"
            else:
                text = f"ok, quality {quality(scores[i]):.2f}"
            text += "".join(f"; report only, {f['at']:.1f} s {f['what']}" for f in seen[i] or [])
            report.append(f"shot {index:02d} seed {seeds[i]}: {text}")
        clip = repo.clip_path(index)
        if pick is None:  # never drop a picked clip: a failed run changes nothing in the short
            kept = "keeps the current clip" if clip.exists() else "keeps the still"
            report.append(f"shot {index:02d}: no usable take, {kept}")
        else:
            clip.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(paths[pick], clip)
            repo.append_take_event({"event": "pick", "clip": str(paths[pick]), "shot": index})
            report.append(f"shot {index:02d}: using seed {seeds[pick]} -> {clip}")
    return report
