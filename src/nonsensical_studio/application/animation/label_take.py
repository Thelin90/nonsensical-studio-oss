"""The owner's review note becomes a label on the take that was on screen: the eval set and training data."""

from pathlib import Path

from nonsensical_studio.application.render.plan_timeline import plan_timeline
from nonsensical_studio.domain.animation.review import parse_time, shot_at
from nonsensical_studio.domain.animation.takes import latest
from nonsensical_studio.ports import MediaProbe, ProjectRepository


def label_take(repo: ProjectRepository, note: str, category: str, probe: MediaProbe, shot: int | None = None,
               keep: list[str] | None = None) -> str:  # fmt: skip
    """'0:23 a third leg' labels the picked take of the shot on screen at 0:23, by the human who typed it."""
    when, _, text = note.partition(" ")
    shot = shot or shot_at(parse_time(when), plan_timeline(repo, probe, animated=True))
    picked = [t for t in latest(repo.take_events()).values() if t.get("shot") == shot and t.get("picked")]
    if not picked:
        raise ValueError(f"shot {shot:02d} has no picked take in takes/manifest.jsonl")
    event = {"event": "label", "clip": picked[-1]["clip"], "shot": shot, "category": category}
    repo.append_take_event(event | ({"keep": keep} if keep else {}) | {"note": note, "by": "human"})
    return f"shot {shot:02d} ({Path(picked[-1]['clip']).name}) labelled {category}: {text}"
