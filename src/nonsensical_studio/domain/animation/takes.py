"""Every generated clip is a take. Takes are never deleted: bad ones are the eval set and future training data.

The manifest (takes/manifest.jsonl) is an append-only log of events:
  {"event": "take",  "clip": "takes/05/ab12cd34-seed2.mp4", "shot": 5, "seed": 2, "prompt": ..., "scores": ...}
  {"event": "pick",  "clip": ..., "shot": 5}
  {"event": "label", "clip": ..., "shot": 5, "category": "shape_change", "note": "grows upwards", "by": "human"}
  {"event": "eval",  "clip": ..., "shot": 5, "scores": ..., "problems": [...], "judge": {...}, "people": [...]}
Later events about a clip win over earlier ones.
"""

import hashlib
from typing import Any

CATEGORIES = ("good", "head_regrowth", "shape_change", "frozen", "missing_action", "limb_loss", "intruder", "steam",
              "blur", "chaos", "caption",
              "wrong_subject",  # the subject does not look like its reference (owner review)
              "unnatural_hands")  # hands or arms move as a person's cannot (owner review)  # fmt: skip


def take_key(prompt: str, still: bytes, frames: int, profile: str = "") -> str:
    """Same prompt + same still + same length (+ same model profile) = same takes; change any and new takes are made.
    The default profile ("") keeps every older take's key."""
    extra = b"\0" + profile.encode() if profile else b""
    return hashlib.sha1(prompt.encode() + b"\0" + still + b"\0" + str(frames).encode() + extra).hexdigest()[:8]


# What a take can be good at on its own (owner: "the running animal in terms of motion is perfect, so even if the
# animal is wrong, from a motion perspective it is a good anchor"). A label may keep some aspects of a bad take.
ASPECTS = ("motion", "identity", "composition", "action", "look")


def latest(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """clip -> its take record, with the newest pick flag and label folded in."""
    takes: dict[str, dict[str, Any]] = {}
    for e in events:
        record = takes.setdefault(e["clip"], {"clip": e["clip"], "shot": e.get("shot")})
        if e["event"] == "take":
            record.update({k: v for k, v in e.items() if k != "event"})
        elif e["event"] == "pick":
            for other in takes.values():
                if other.get("shot") == e.get("shot"):
                    other["picked"] = False
            record["picked"] = True
            record["shot"] = e.get("shot", record["shot"])  # a take re-used after the shots were renumbered
            record["picked_by"] = e.get("by", "job")  # owner-by-eye, claude-by-eye, or the job's own best take
        elif e["event"] == "eval":
            record.update({k: v for k, v in e.items() if k in ("scores", "problems", "judge", "people")})
        elif e["event"] == "label":
            record["label"], record["note"] = e["category"], e.get("note", "")
            record["keep"] = e.get("keep", [])  # aspects the owner wants kept, e.g. ["motion"]
            record["by"] = e.get("by", "human")
    return takes


def labelled(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The eval set: every take a human (or a by-eye override) has labelled."""
    return [t for t in latest(events).values() if t.get("label")]


def to_redo(events: list[dict[str, Any]]) -> list[int]:
    """Shots whose picked take carries a fault label: the agent makes them again."""
    return sorted(
        {t["shot"] for t in latest(events).values() if t.get("picked") and t.get("label") not in (None, "good")}
    )


def preference_pairs(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """(good, bad) take pairs of the same shot: training data for a later DPO round on the video model."""
    by_shot: dict[Any, dict[str, list[dict[str, Any]]]] = {}
    for t in labelled(events):
        if t.get("by", "human").startswith("claude"):
            continue  # pending a human: never training data
        side = "good" if t["label"] == "good" else "bad"
        by_shot.setdefault(t["shot"], {"good": [], "bad": []})[side].append(t)
    # rejected_keeps: the bad take's kept aspects, not negative examples
    return [{"shot": shot, "chosen": g["clip"], "rejected": b["clip"], "why": b["label"],
             "rejected_keeps": b.get("keep", [])}
            for shot, sides in by_shot.items() for g in sides["good"] for b in sides["bad"]]  # fmt: skip


def caught(take: dict[str, Any]) -> bool:
    """Did the automatic checks (metrics, then judge) reject this take? The people check verifies `intruder` labels
    too, though it never blocks a take."""
    judge, intruder = take.get("judge") or {}, take.get("label") == "intruder" and bool(take.get("people"))
    return bool(take.get("problems")) or judge.get("passed") is False or intruder


def explicit(take: dict[str, Any]) -> bool:
    """A label someone actually gave (a review note, a by-eye pick). 'implicit' = only 'not flagged in review':
    weaker evidence, so a disagreement there is a question for the owner, not a red gate. A label Claude proposed
    (by "claude-…") is pending until the owner confirms it with `just review`, so it is treated the same way."""
    by = take.get("by", "human")
    return by != "implicit" and not by.startswith("claude")


def eval_table(takes: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Per label: how many takes, how many the gate + judge rejected. For 'good' a rejection is a false alarm."""
    table: dict[str, dict[str, int]] = {}
    for t in takes:
        row = table.setdefault(t["label"], {"takes": 0, "rejected": 0})
        row["takes"] += 1
        row["rejected"] += int(caught(t))
    return table
