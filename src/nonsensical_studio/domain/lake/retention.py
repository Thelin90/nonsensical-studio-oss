"""Staying under the R2 free tier (docs/data-lake.md, "A file is retired and purged").

Retire = mark live=False in bronze (an SCD2 change, so the decision is kept). Purge = delete the bytes of retired
files that are still stored. Pinned files (labelled, picked, approved stills, final renders, voice) never retire.
"""

from typing import Any

Row = dict[str, Any]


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


def stored_bytes(media: list[Row]) -> int:
    """Bucket usage from metadata alone (no list call): the stored object sizes."""
    return sum(int(m.get("object_bytes") or 0) for m in media if m["stored"])
