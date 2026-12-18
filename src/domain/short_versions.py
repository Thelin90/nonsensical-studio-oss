"""Versions of a short and how the harness compares with the owner (docs/data-lake.md, "Shorts and the pick eval").

A version is a lineup (shot -> take) after a burst of picks: one job run, or one review session by eye. Replaying
the manifest's pick events in order rebuilds every short we effectively had. The harness lineup is the job's own
picks (gate + judge, no eyes). The owner's choices are the reference; agreement per version, over time, shows
whether the harness is getting closer to the owner."""

from typing import Any

Row = dict[str, Any]
GAP_SECONDS = 30 * 60  # picks further apart than this are separate sessions
HARNESS = "job"
OWNER = "owner-by-eye"


def _seconds(iso: str | None) -> float | None:
    from datetime import datetime

    return datetime.fromisoformat(iso).timestamp() if iso else None


def versions(picks: list[Row]) -> list[Row]:
    """picks: {"shot", "clip", "by", "when"} in manifest order. A new version starts when who picked changes, a shot
    is picked twice in one burst, or the picks are more than 30 minutes apart. Each version holds the whole lineup
    as it stood after its picks."""
    out: list[Row] = []
    lineup: dict[int, str] = {}
    group: list[Row] = []

    def close() -> None:
        if not group:
            return
        for p in group:
            lineup[p["shot"]] = p["clip"]
        out.append(
            {
                "id": f"v{len(out) + 1}",
                "by": group[0]["by"],
                "when": group[-1]["when"],
                "changed": sorted({p["shot"] for p in group}),
                "lineup": dict(lineup),
            }
        )

    for p in picks:
        last = group[-1] if group else None
        t, lt = _seconds(p.get("when")), _seconds(last.get("when")) if last else None
        split = last is not None and (
            p["by"] != last["by"]
            or p["shot"] in {g["shot"] for g in group}
            or (t is not None and lt is not None and t - lt > GAP_SECONDS)
        )
        if split:
            close()
            group = []
        group.append(p)
    close()
    return out


def harness_lineup(picks: list[Row]) -> dict[int, str]:
    """What the harness alone would ship: each shot's latest pick made by the job itself."""
    lineup: dict[int, str] = {}
    for p in picks:
        if p["by"] == HARNESS:
            lineup[p["shot"]] = p["clip"]
    return lineup


def owner_choices(picks: list[Row]) -> dict[int, str]:
    """The owner's reference: each shot's latest pick made by the owner."""
    lineup: dict[int, str] = {}
    for p in picks:
        if p["by"] == OWNER:
            lineup[p["shot"]] = p["clip"]
    return lineup


def agreement(lineup: dict[int, str], reference: dict[int, str]) -> Row:
    """How many of the owner's chosen shots this lineup already had right, and which it had wrong."""
    shots = sorted(reference)
    wrong = [s for s in shots if lineup.get(s) != reference[s]]
    return {"same": len(shots) - len(wrong), "total": len(shots), "wrong": wrong}


def preference_pairs(lineup: dict[int, str], chosen: dict[int, str]) -> list[Row]:
    """One pair per shot where the owner chose differently from the lineup: preferred take vs the rejected one."""
    return [
        {"shot": s, "chosen": chosen[s], "rejected": lineup[s]}
        for s in sorted(chosen)
        if s in lineup and lineup[s] != chosen[s]
    ]
