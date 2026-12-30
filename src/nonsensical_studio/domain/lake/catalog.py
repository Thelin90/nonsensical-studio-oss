"""Rules for the lake explorer (docs/data-lake.md, "Explore and query"): which schema a table belongs to, which SQL
is allowed, and which values point at media."""

import re
from difflib import SequenceMatcher
from typing import Any

SCHEMAS = ("raw", "bronze", "feature_store", "obt", "search")  # pipeline order: obt sits on the feature store
READ_ONLY = {"SELECT", "EXPLAIN"}  # DuckDB statement types; DESCRIBE/SHOW/SUMMARIZE parse as SELECT
MAX_ROWS = 5000


def schema_for(table: str, lance: bool = False) -> str:
    """obt_* -> obt, raw_* -> raw, brz_* -> bronze, entity_/asset_/feat_* -> feature_store, Lance -> search."""
    prefixes = {"obt_": "obt", "raw_": "raw", "brz_": "bronze"}
    return "search" if lance else next((s for p, s in prefixes.items() if table.startswith(p)), "feature_store")


def is_read_only(statement_types: list[str]) -> bool:
    """True when every statement only reads. An empty list (nothing to run) is not allowed."""
    return bool(statement_types) and all(t.upper() in READ_ONLY for t in statement_types)


def cap_rows(rows: list[Any], limit: int = MAX_ROWS) -> tuple[list[Any], bool]:
    """(the first `limit` rows, whether more were cut)."""
    return rows[:limit], len(rows) > limit


def changed_words(old: str, new: str) -> list[tuple[str, str]]:
    """Word diff for showing how a prompt changed: [(op, text)] with op in {'same', 'del', 'add'}."""
    a, b = re.findall(r"\S+\s*", old), re.findall(r"\S+\s*", new)  # a word with its trailing space
    out: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("same", "".join(a[i1:i2])))
            continue
        out += [("del", "".join(a[i1:i2]))] * (i2 > i1) + [("add", "".join(b[j1:j2]))] * (j2 > j1)
    return out


def parse_queries(text: str, by: str) -> list[dict[str, str]]:
    """A seed .sql file: each query opens with '-- name: <id>', then '-- <title>'."""
    out = []
    for block in re.split(r"^-- name: *", text, flags=re.M)[1:]:
        qid, _, sql = block.partition("\n")
        title = sql.splitlines()[0].removeprefix("--").strip() if sql.strip() else qid
        out.append({"query_id": qid.strip(), "title": title, "sql": sql.strip() + "\n", "by": by})
    return out
