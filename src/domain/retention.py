"""Staying under the R2 free tier (docs/data-lake.md, "A file is retired and purged").

Retire = mark live=False in bronze (an SCD2 change, so the decision is kept). Purge = delete the bytes of retired
files that are still stored. Pinned files (labelled, picked, approved stills, final renders, voice) never retire.
"""

from typing import Any

Row = dict[str, Any]

# cheapest loss first; tier 4 breaks "never delete a take" and needs the owner's OK each time
TIERS = {
    1: "processed files that can be rebuilt from raw (contact sheets, frames)",
    2: "old render versions",
    3: "FLUX tries that were never picked",
    4: "unlabelled takes that failed the gate and were never picked (owner OK required)",
}


def retire(media: list[Row], ids: list[str], reason: str) -> tuple[list[Row], list[str]]:
    """(media rows with live=False on the ids and their processed children, ids refused because pinned)."""
    refused = [m["media_id"] for m in media if m["media_id"] in ids and m["pinned"]]
    gone = {i for i in ids if i not in refused}
    out = []
    for m in media:
        if m["live"] and (m["media_id"] in gone or m.get("parent_media_id") in gone):
            m = {**m, "live": False, "live_reason": reason}
        out.append(m)
    return out, refused


def purge_plan(media: list[Row]) -> list[str]:
    """Ids whose bytes must be deleted: retired but still stored."""
    return [m["media_id"] for m in media if not m["live"] and m["stored"]]


def tier_candidates(media: list[Row], tier: int) -> list[Row]:
    """Media a tier would retire (never pinned, only live)."""
    want = {
        1: lambda m: m["layer"] == "processed",
        2: lambda m: m["kind"] == "old_render",
        3: lambda m: m["kind"] == "try",
    }
    want[4] = lambda m: m["kind"] == "take"
    return [m for m in media if m["live"] and not m["pinned"] and want[tier](m)]


def stored_bytes(media: list[Row]) -> int:
    """Bucket usage from metadata alone (no list call): the stored object sizes."""
    return sum(int(m.get("object_bytes") or 0) for m in media if m["stored"])
