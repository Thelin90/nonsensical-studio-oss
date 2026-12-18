from pathlib import Path
from typing import Any, Protocol


class LakeQuery(Protocol):
    """SQL over the lake (docs/data-lake.md, "Explore and query"): Delta and Lance read natively, plus search."""

    def catalog(self) -> list[dict[str, Any]]: ...  # [{schema, table, format, columns: [{name, type}]}]
    def query(self, sql: str) -> dict[str, Any]: ...  # {columns, rows, truncated, ms} or raises ValueError
    def history(self, schema: str, table: str) -> list[dict[str, Any]]: ...  # Delta commits, newest first
    def media_path(self, key: str) -> Path: ...  # a local file for a raw/ or processed/ key (fetched once)
