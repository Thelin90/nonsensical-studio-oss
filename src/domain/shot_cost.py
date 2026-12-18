"""What each shot cost and what came out of it (CLAUDE.md, "The hook reuses the best approved take"): takes, GPU
time, how many the gate, the judge and the owner let through, and the kind of motion the prompt asked for. The
thinker should prefer motion kinds with the best accepted rate per GPU-hour."""

import re
from statistics import median
from typing import Any

Row = dict[str, Any]

LIMBS = r"\b(walk\w*|step\w*|scratch\w*|kick\w*|run\w*|jump\w*|danc\w*|dig\w*|flap\w*|shift\w* its weight|pecks?)\b"
CAMERA = r"\b(push-in|pull-back|pan\w*|dolly|zoom\w*)\b"
SECONDARY = r"\b(flutter\w*|ruffl\w*|breath\w*|smoke|steam|flicker\w*|drift\w*|mist|sways?)\b"


def motion_kind(prompt: str) -> str:
    """The motion the prompt asks of the subject, from cheapest to riskiest for Wan."""
    p = prompt.lower()
    subject = re.search(r"\b(white feathered figure|chicken|mike)\b", p)
    if subject and re.search(LIMBS, p):
        return "subject limbs"
    if subject and re.search(SECONDARY, p):
        return "subject still + secondary"
    if re.search(LIMBS, p) or re.search(SECONDARY, p):
        return "others move"
    return "camera only" if re.search(CAMERA, p) else "other"


def wan_seconds(timings: list[Row]) -> float:
    """Typical seconds for one Wan take (the median of all logged animate calls)."""
    secs = [t["seconds"] for t in timings if str(t.get("model", "")).startswith("wan") and t.get("ok")]
    return median(secs) if secs else 0.0


def shot_costs(events: list[Row], timings: list[Row]) -> list[Row]:
    """One row per shot: takes, gpu_hours, gate_passed, judge_passed, owner_ok, owner_flagged, kinds."""
    takes = [e for e in events if e.get("event") == "take" and e.get("shot") is not None]
    labels = [e for e in events if e.get("event") == "label" and e.get("by") == "human"]
    owner_picks = {e["clip"] for e in events if e.get("event") == "pick" and e.get("by") == "owner-by-eye"}
    good = {e["clip"] for e in labels if e.get("category") == "good"} | owner_picks
    bad = {e["clip"] for e in labels if e.get("category") != "good"}
    per = wan_seconds(timings)
    out = []
    for shot in sorted({int(t["shot"]) for t in takes}):
        mine = {t["clip"]: t for t in takes if int(t["shot"]) == shot}  # the latest record per take file
        rows = list(mine.values())
        gate = [t for t in rows if not t.get("problems")]
        judge = [t for t in gate if (t.get("judge") or {}).get("passed") is not False]
        kinds = sorted({motion_kind(t.get("prompt") or "") for t in rows if t.get("prompt")})
        out.append({
            "shot": shot, "takes": len(rows), "gpu_hours": round(len(rows) * per / 3600, 1),
            "gate_passed": len(gate), "judge_passed": len(judge),
            "owner_ok": len([c for c in mine if c in good and c not in bad]),
            "owner_flagged": len([c for c in mine if c in bad]), "kinds": kinds,
        })  # fmt: skip
    return out
