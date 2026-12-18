"""Change sets for the lake (docs/data-lake.md, "Four layers").

SCD2 (bronze): every change closes the current row and opens a new one, so history is kept.
SCD1 (feature store): one current row per key, overwritten in place, no history.
Both are pure: rows in, rows out. The adapter decides how to write them.
"""

import hashlib
import json
from typing import Any

Row = dict[str, Any]
SCD2_COLUMNS = ("valid_from", "valid_to", "is_current", "row_hash")


def row_hash(row: Row) -> str:
    """Hash of the business columns only, so re-loading the same data changes nothing. A null and a missing column
    hash the same (a table's columns are the union over all rows, so most rows have nulls for others' columns)."""
    body = {k: v for k, v in row.items() if k not in SCD2_COLUMNS and v is not None}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _key(row: Row, key: tuple[str, ...]) -> tuple[Any, ...]:
    return tuple(row[k] for k in key)


def scd2(
    table: list[Row], incoming: list[Row], key: tuple[str, ...], now: str, close_missing: bool = False
) -> list[Row]:
    """The whole table after applying `incoming` at time `now`.

    A key whose row_hash is unchanged writes nothing; a changed key closes the old row (valid_to = now) and opens a
    new current one; close_missing also closes current keys absent from incoming (a lesson removed from the yaml).
    """
    current = {_key(r, key): r for r in table if r["is_current"]}
    closed: dict[tuple[Any, ...], Row] = {}
    opened: list[Row] = []
    seen = set()
    for row in incoming:
        k = _key(row, key)
        seen.add(k)
        h = row_hash(row)
        old = current.get(k)
        if old and row_hash(old) == h:  # what is stored, not the stored hash: a lost column must re-version
            continue
        if old:
            closed[k] = {**old, "valid_to": now, "is_current": False}
        opened.append({**row, "valid_from": now, "valid_to": None, "is_current": True, "row_hash": h})
    if close_missing:
        closed |= {k: {**r, "valid_to": now, "is_current": False} for k, r in current.items() if k not in seen}
    kept = [r for r in table if not (r["is_current"] and _key(r, key) in closed)]
    return kept + list(closed.values()) + opened


def current(table: list[Row]) -> list[Row]:
    """The current version of every key (what the feature store is built from)."""
    return [{k: v for k, v in r.items() if k not in SCD2_COLUMNS} for r in table if r["is_current"]]


def as_of(table: list[Row], when: str) -> list[Row]:
    """Rows as they were at `when` (point-in-time reads for evals)."""
    return [r for r in table if r["valid_from"] <= when and (r["valid_to"] is None or r["valid_to"] > when)]


def scd1(table: list[Row], incoming: list[Row], key: tuple[str, ...]) -> tuple[list[Row], bool]:
    """(the new table, whether anything changed). SCD1: incoming is the full current truth; keys not in it are gone."""
    new = sorted(incoming, key=lambda r: json.dumps(_key(r, key), default=str))
    old = sorted(table, key=lambda r: json.dumps(_key(r, key), default=str))
    return new, json.dumps(new, sort_keys=True, default=str) != json.dumps(old, sort_keys=True, default=str)


def history(versions: list[tuple[str, Row]]) -> list[Row]:
    """SCD2 rows from a time-ordered list of (valid_from, row) for ONE key: each version is valid until the next.

    Used where the history is known from the source itself (every prompt text a take was made with), so the rows are
    rebuilt the same way on every run instead of depending on when `just lake` happened to run.
    """
    rows = []
    for i, (start, row) in enumerate(versions):
        end = versions[i + 1][0] if i + 1 < len(versions) else None
        rows.append({**row, "valid_from": start, "valid_to": end, "is_current": end is None, "row_hash": row_hash(row)})
    return rows
