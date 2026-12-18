"""Rules for the lake explorer (docs/data-lake.md, "Explore and query"): which schema a table belongs to, which SQL
is allowed, and which values point at media."""

import re
from typing import Any

SCHEMAS = ("raw", "bronze", "feature_store", "obt", "search")  # pipeline order: obt sits on the feature store
READ_ONLY = {"SELECT", "EXPLAIN"}  # DuckDB statement types; DESCRIBE/SHOW/SUMMARIZE parse as SELECT
MAX_ROWS = 5000
IMAGE = (".webp", ".png", ".jpg", ".jpeg")
VIDEO = (".mp4", ".mov")


def schema_for(table: str, lance: bool = False) -> str:
    """obt_* -> obt, raw_* -> raw, brz_* -> bronze, entity_/asset_/feat_* -> feature_store, Lance -> search."""
    if lance:
        return "search"
    if table.startswith("obt_"):
        return "obt"
    if table.startswith("raw_"):
        return "raw"
    if table.startswith("brz_"):
        return "bronze"
    return "feature_store"


def is_read_only(statement_types: list[str]) -> bool:
    """True when every statement only reads. An empty list (nothing to run) is not allowed."""
    return bool(statement_types) and all(t.upper() in READ_ONLY for t in statement_types)


def media_kind(value: Any) -> str | None:
    """'image' or 'video' when a value names a lake file (raw/..., processed/...) or a project media path."""
    if not isinstance(value, str) or len(value) > 500:
        return None
    lower = value.lower()
    if lower.endswith(IMAGE):
        return "image"
    if lower.endswith(VIDEO):
        return "video"
    return None


def cap_rows(rows: list[Any], limit: int = MAX_ROWS) -> tuple[list[Any], bool]:
    """(the first `limit` rows, whether more were cut)."""
    return rows[:limit], len(rows) > limit


def changed_words(old: str, new: str) -> list[tuple[str, str]]:
    """Word diff for showing how a prompt changed: [(op, text)] with op in {'same', 'del', 'add'}."""
    from difflib import SequenceMatcher

    a, b = re.findall(r"\S+\s*", old), re.findall(r"\S+\s*", new)  # a word with its trailing space
    out: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("same", "".join(a[i1:i2])))
        else:
            if i2 > i1:
                out.append(("del", "".join(a[i1:i2])))
            if j2 > j1:
                out.append(("add", "".join(b[j1:j2])))
    return out
