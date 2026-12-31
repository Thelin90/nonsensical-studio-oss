"""Real pictures of a real subject: which licences we keep, which pictures are new, and their file names."""

import re
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

PICTURES = (".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".webp")


def licence_ok(licence: str, allowed: str) -> bool:
    """`allowed` matches the whole licence name, lower case, dashes as spaces ("CC BY-SA 4.0" -> "cc by sa 4.0")."""
    return bool(re.fullmatch(allowed, re.sub(r"[-_\s]+", " ", licence.strip().lower())))


def not_gathered(real: bool | None, query: str) -> str:
    """Why we gather no pictures, or "" for a real subject with a name to search for."""
    if real is None:
        return "the research marks the subject neither real nor fictional (refs/subject.yaml `real`)"
    return "the subject is fictional" if not real else "" if query.strip() else "the subject has no name to search"


def fresh(pictures: list[dict[str, Any]], rows: list[dict[str, Any]], allowed: str) -> list[dict[str, Any]]:
    """Pictures with a kept licence whose url no row lists yet, each url once: a listed picture is never fetched."""
    seen = {r["url"] for r in rows}
    return list({p["url"]: p for p in pictures if licence_ok(p["licence"], allowed) and p["url"] not in seen}.values())


def file_name(sha256: str, url: str) -> str:
    suffix = PurePosixPath(urlparse(url).path).suffix.lower()
    return sha256[:16] + (suffix if suffix in PICTURES else ".jpg")
