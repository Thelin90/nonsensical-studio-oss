from typing import Any

import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked
from nonsensical_studio.models.animation.contracts import AnimateShot, ClipScoreLine, TakeEvent

EVENTS: list[dict[str, Any]] = [
    {"event": "take", "clip": "takes/01/ab12-seed1.mp4", "shot": 1, "seed": 1, "key": "ab12", "prompt": "a lamp",
     "frames": 121, "scores": {"motion": 0.4, "drift": 0.9}, "problems": []},
    {"event": "take", "clip": "takes/01/ab12-seed2.mp4", "shot": 1, "seed": None, "key": "ab12"},
    {"event": "eval", "clip": "takes/01/ab12-seed1.mp4", "shot": 1, "scores": {"motion": 0.4}, "problems": ["frozen"],
     "judge": {"passed": False, "categories": ["frozen"], "reasons": "still", "checks": []}},
    {"event": "pick", "clip": "takes/01/ab12-seed1.mp4", "shot": 1, "by": "human", "ts": "2026-01-01T10:00:00"},
    {"event": "label", "clip": "takes/01/ab12-seed1.mp4", "shot": 1, "category": "good", "by": "human",
     "keep": ["motion"], "note": "0:03 nice"},
]  # fmt: skip


def test_take_events_accept_every_event_kind() -> None:
    assert checked(EVENTS, TakeEvent, "manifest.jsonl") == EVENTS


@pytest.mark.parametrize(
    "broken, field",
    [
        ({"event": "retake"}, "event"),
        ({"shot": 0}, "shot"),
        ({"seed": "one"}, "seed"),
        ({"scores": {"motion": "fast"}}, "scores"),
        ({"keep": ["vibes"]}, "keep"),
    ],
)
def test_take_events_reject_a_broken_row(broken: dict[str, Any], field: str) -> None:
    with pytest.raises(ContractError, match=f"manifest.jsonl row 2 field {field}"):
        checked([EVENTS[0], EVENTS[0] | broken], TakeEvent, "manifest.jsonl")


def test_a_label_names_its_category() -> None:
    label = {k: v for k, v in EVENTS[4].items() if k != "category"}
    with pytest.raises(ContractError, match="label_has_category"):
        checked([label], TakeEvent, "manifest.jsonl")


def test_animate_shots() -> None:
    shots = [{"shot": 1, "prompt": "a lamp flickers"},
             {"shot": 2, "prompt": "a hand waves", "checks": ["Is a hand waving?"], "keep": ["the pose"],
              "gate": {"min_motion": 0.2}, "intentional_still": False}]  # fmt: skip
    assert checked(shots, AnimateShot, "animate.json") == shots
    with pytest.raises(ContractError, match="row 1 field prompt"):
        checked([{"shot": 1, "checks": []}], AnimateShot, "animate.json")


def test_clip_score_line() -> None:
    line = {"regrowth": 0.0, "head": 0.1, "motion": 0.5, "drift": 0.9, "aesthetic": 5.5, "sharpness": 1.0}
    assert checked([line], ClipScoreLine, "clip_score_worker.py")
    with pytest.raises(ContractError, match="field motion"):
        checked([line | {"motion": None}], ClipScoreLine, "clip_score_worker.py")
