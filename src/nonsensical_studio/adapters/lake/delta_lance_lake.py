"""The lake on disk or on Cloudflare R2 (docs/data-lake.md, "Storage").

- tables: Delta (delta-rs, no Spark) under <lake>/delta/<table>
- search: Lance under <lake>/lance/feat_search.lance, with a BM25 (inverted) index on `text`
- files: <lake>/raw/... and <lake>/processed/...; on R2 every file also sits once in a local cache by checksum,
  so training, judging and evals read local disk and never stream from the bucket.

LAKE_URI picks the place: a folder path (default <repo>/lake) or s3://<bucket> on any S3-compatible server, given
LAKE_ENDPOINT, LAKE_ACCESS_KEY_ID and LAKE_SECRET_ACCESS_KEY: a local server now (VersityGW), Cloudflare R2
or AWS S3 later, with the same code. Keys come from ~/.config/nonsensical-studio/lake.env and are never printed.
"""

import atexit
import contextlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

import lance
import pyarrow as pa
import pyarrow.fs as pafs
from deltalake import DeltaTable, write_deltalake

from nonsensical_studio.domain.lake.budget import check

Row = dict[str, Any]
JSON_COLUMNS = {
    "tags",
    "roles",
    "checks",
    "problems",
    "categories",
    "params",
    "outputs",
    "evidence",
    "lesson_ids",
    "exemplar_ids",
    "versions",
    "result",
    "model_ids",
}
CACHE = Path.home() / ".cache" / "nonsensical-lake" / "objects"
LEDGER = Path.home() / ".cache" / "nonsensical-lake" / "r2-ops.json"  # {"2026-12": {"class_a": n, "class_b": n}}


class Ledger:
    """This month's remote operations, counted locally, checked BEFORE each call (domain/lake/budget.py)."""

    def __init__(self, path: Path = LEDGER) -> None:
        self.path = path
        self.month = time.strftime("%Y-%m")
        self.stored_bytes = 0  # set by the build from bronze (sum of stored object sizes)

    def _load(self) -> dict[str, dict[str, int]]:
        data: dict[str, dict[str, int]] = json.loads(self.path.read_text()) if self.path.exists() else {}
        return data

    def spend(self, op: str, count: int = 1, add_bytes: int = 0) -> None:
        data = self._load()
        used = data.setdefault(self.month, {"class_a": 0, "class_b": 0})
        for warning in check({**used, "stored_bytes": self.stored_bytes}, op, count, add_bytes):
            print(f"R2 budget: {warning}")
        used[op] += count
        self.stored_bytes += add_bytes
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data))


def _to_arrow(rows: list[Row]) -> pa.Table:
    columns = list(dict.fromkeys(k for r in rows for k in r))  # every row's keys: from_pylist only reads the first row
    plain = [{k: json.dumps(r.get(k)) if k in JSON_COLUMNS else r.get(k) for k in columns} for r in rows]
    table = pa.Table.from_pylist(plain)
    fields = [pa.field(f.name, pa.string()) if pa.types.is_null(f.type) else f for f in table.schema]
    return table.cast(pa.schema(fields))


def _from_arrow(table: pa.Table) -> list[Row]:
    rows = table.to_pylist()
    return [{k: json.loads(v) if k in JSON_COLUMNS and isinstance(v, str) else v for k, v in r.items()} for r in rows]


class DeltaLanceLake:
    def __init__(self, uri: str) -> None:
        self.uri = uri.rstrip("/")
        self.remote = uri.startswith("s3://")
        self.options: dict[str, str] = {}
        self.local_server = False
        self.ledger = Ledger()
        if self.remote:
            endpoint = os.environ[
                "LAKE_ENDPOINT"
            ]  # http://127.0.0.1:9000 (local VersityGW) or https://<id>.r2.cloudflarestorage.com
            self.local_server = endpoint.startswith("http://127.0.0.1") or endpoint.startswith("http://localhost")
            self.options = {
                "AWS_ENDPOINT_URL": endpoint,
                "AWS_REGION": "auto" if "r2.cloudflarestorage" in endpoint else "us-east-1",
                "AWS_ACCESS_KEY_ID": os.environ["LAKE_ACCESS_KEY_ID"],
                "AWS_SECRET_ACCESS_KEY": os.environ["LAKE_SECRET_ACCESS_KEY"],
                "AWS_S3_ALLOW_UNSAFE_RENAME": "true",  # one writer (us), so no lock service is needed
            }
            if endpoint.startswith("http://"):
                if not self.local_server:
                    raise ValueError("plain http is only allowed for a lake server on this machine")
                self.options["AWS_ALLOW_HTTP"] = "true"
            atexit.register(pafs.finalize_s3)  # pyarrow's S3 client must be closed before exit
            self.fs: pafs.FileSystem = pafs.S3FileSystem(
                endpoint_override=endpoint.split("://", 1)[1],
                scheme=endpoint.split("://", 1)[0],
                region=self.options["AWS_REGION"],
                access_key=self.options["AWS_ACCESS_KEY_ID"],
                secret_key=self.options["AWS_SECRET_ACCESS_KEY"],
            )
            self.root = self.uri.removeprefix("s3://")
        else:
            Path(self.uri).mkdir(parents=True, exist_ok=True)
            self.fs = pafs.LocalFileSystem()
            self.root = self.uri

    # ---- tables (Delta) ----
    def _table_uri(self, table: str) -> str:
        return f"{self.uri}/delta/{table}"

    def set_stored_bytes(self, n: int) -> None:
        self.ledger.stored_bytes = n

    def _spend(self, op: str, count: int = 1, add_bytes: int = 0) -> None:
        if self.remote and not self.local_server:  # a paid cloud bucket (R2, S3): count against the free tier
            self.ledger.spend(op, count, add_bytes)

    def read(self, table: str) -> list[Row]:
        self._spend("class_b", 20)  # log + checkpoint + parquet files of a small table; generous on purpose
        try:
            dt = DeltaTable(self._table_uri(table), storage_options=self.options or None)
        except Exception:  # not written yet
            return []
        return _from_arrow(dt.to_pyarrow_table())

    def write(self, table: str, rows: list[Row]) -> None:
        if not rows:
            return
        self._spend("class_a", 20)
        write_deltalake(
            self._table_uri(table),
            _to_arrow(rows),
            mode="overwrite",
            schema_mode="overwrite",
            storage_options=self.options or None,
        )

    def append(self, table: str, rows: list[Row]) -> None:
        if rows:
            self._spend("class_a", 20)
            write_deltalake(
                self._table_uri(table),
                _to_arrow(rows),
                mode="append",
                schema_mode="merge",
                storage_options=self.options or None,
            )

    # ---- files (raw / processed) ----
    def put_file(self, local: Path, key: str) -> None:
        dest = f"{self.root}/{key}"
        self.fs.create_dir(dest.rsplit("/", 1)[0], recursive=True)
        if not self.remote:
            Path(dest).unlink(missing_ok=True)
            try:
                os.link(local, dest)  # same disk: a hardlink, no second copy
            except OSError:
                shutil.copy2(local, dest)
            return
        self._spend("class_a", 2, add_bytes=local.stat().st_size)  # 2: a large file may need a multipart upload
        with local.open("rb") as src, self.fs.open_output_stream(dest) as out:
            shutil.copyfileobj(src, out)

    def delete_file(self, key: str) -> None:
        with contextlib.suppress(FileNotFoundError):  # already gone: purging is idempotent
            self.fs.delete_file(f"{self.root}/{key}")

    def local_path(self, key: str, checksum: str) -> Path:
        """Load once: a local file for this object, fetched from R2 only if the cache misses."""
        if not self.remote:
            return Path(self.root) / key
        cached = CACHE / checksum / Path(key).name
        if not cached.exists():
            self._spend("class_b")
            cached.parent.mkdir(parents=True, exist_ok=True)
            with self.fs.open_input_stream(f"{self.root}/{key}") as src, cached.open("wb") as out:
                shutil.copyfileobj(src, out)
        return cached

    # ---- search (Lance) ----
    def _search_uri(self) -> str:
        return f"{self.uri}/lance/feat_search.lance"

    def index_search(self, rows: list[Row]) -> None:
        if not rows:
            return
        self._spend("class_a", 50)
        schema = pa.schema(
            [
                ("ref_id", pa.string()),
                ("ref_kind", pa.string()),
                ("text", pa.string()),
                ("uri", pa.string()),
                ("content_hash", pa.string()),
                ("embedding", pa.list_(pa.float32(), 768)),  # CLIP ViT-L/14, L2-normalised; null until embedded
            ]
        )
        table = pa.Table.from_pylist([{f: r.get(f) for f in schema.names} for r in rows], schema=schema)
        ds = lance.write_dataset(table, self._search_uri(), mode="overwrite", storage_options=self.options or None)
        ds.create_scalar_index("text", index_type="INVERTED")  # BM25; vectors are searched exactly (small table)

    def search(self, query: str, limit: int = 5) -> list[Row]:
        self._spend("class_b", 20)
        ds = lance.dataset(self._search_uri(), storage_options=self.options or None)
        rows: list[Row] = ds.to_table(full_text_query=query, limit=limit).to_pylist()
        return rows

    def search_rows(self) -> list[Row]:
        self._spend("class_b", 20)
        try:
            ds = lance.dataset(self._search_uri(), storage_options=self.options or None)
        except Exception:  # not written yet
            return []
        rows: list[Row] = ds.to_table().to_pylist()
        for r in rows:  # older tables had text only
            for f in ("uri", "content_hash", "embedding"):
                r.setdefault(f, None)
        return rows
