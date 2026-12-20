from pathlib import Path
from typing import Any, Protocol

Row = dict[str, Any]


class Lake(Protocol):
    """Where the data lake lives (docs/data-lake.md): Delta tables, the Lance search table, raw and processed files.

    Local folder for tests and offline work, a private Cloudflare R2 bucket in use; the code path is the same.
    """

    def read(self, table: str) -> list[Row]: ...
    def write(self, table: str, rows: list[Row]) -> None: ...  # replace the table (a new Delta version)
    def append(self, table: str, rows: list[Row]) -> None: ...
    def put_file(self, local: Path, key: str) -> None: ...  # upload once; key like raw/<project>/...
    def delete_file(self, key: str) -> None: ...
    def local_path(self, key: str, checksum: str) -> Path: ...  # load once to disk, then always read locally
    def index_search(self, rows: list[Row]) -> None: ...  # Lance feat_search, BM25 over `text`
    def search(self, query: str, limit: int = 5) -> list[Row]: ...
    def search_rows(self) -> list[Row]: ...
    def set_stored_bytes(self, n: int) -> None: ...  # bucket size from bronze, for the free-tier guard
