"""DuckDB over the lake (docs/data-lake.md, "Explore and query").

Delta tables are read with the delta extension (`delta_scan`), Lance with the lance extension (scans, `lance_fts` for
BM25, `lance_vector_search` for ANN, `lance_hybrid_search`), straight from the S3 server: no copies. Every table is a
view in one of four schemas (raw, bronze, feature_store, search), found by listing the bucket like Starburst's schema
discovery. Queries are read-only and capped. `embed('text')` turns text into a CLIP vector for ANN.
"""

import os
import threading
import time
from pathlib import Path
from typing import Any

import duckdb
from deltalake import DeltaTable

from nonsensical_studio.adapters.lake.delta_lance_lake import DeltaLanceLake
from nonsensical_studio.domain.lake.catalog import MAX_ROWS, SCHEMAS, cap_rows, is_read_only, schema_for
from nonsensical_studio.domain.lake.obt import ASSETS, assets_view, entity_view, grain_table

TIMEOUT_S = 60


class DuckDbLake:
    def __init__(self, lake: DeltaLanceLake, embed: Any = None) -> None:
        self.lake = lake
        self.bucket = lake.uri.rstrip("/")  # s3://nonsensical-lake or a local folder
        self.db = duckdb.connect()
        self.lock = threading.Lock()
        self.db.execute("SET memory_limit='1GB'; SET threads=2")
        for ext in ("httpfs", "delta", "lance"):
            self.db.execute(f"INSTALL {ext}; LOAD {ext}")
        if lake.remote:
            self._secret()
        self.embed = embed
        if embed is not None:  # CLIP text tower in its own process: embed('a chicken with a head') -> FLOAT[]
            self.db.create_function("embed", embed, ["VARCHAR"], "FLOAT[]", side_effects=False)
        self.refresh()
        self._macros()

    def _macros(self) -> None:
        """Short forms for the editor: bm25('wing drop'), ann('a chicken with a head'), hybrid('...'), each k := 20."""
        p = self.lance_path()
        self.db.execute(
            f"CREATE OR REPLACE MACRO bm25(q, k := 20) AS TABLE SELECT * FROM lance_fts('{p}', 'text', q, k := k)"
        )
        if self.embed is not None:
            self.db.execute(
                f"CREATE OR REPLACE MACRO ann(q, k := 20) AS TABLE "
                f"SELECT * FROM lance_vector_search('{p}', 'embedding', embed(q), k := k)"
            )
            self.db.execute(  # text finds images: rank image rows only (CLIP puts text nearer text)
                f"CREATE OR REPLACE MACRO ann_images(q, k := 20) AS TABLE "
                f"SELECT * FROM lance_vector_search('{p}', 'embedding', embed(q), k := k * 20) "
                f"WHERE uri IS NOT NULL ORDER BY _distance LIMIT k"
            )
            self.db.execute(
                f"CREATE OR REPLACE MACRO hybrid(q, k := 20, alpha := 0.5) AS TABLE "
                f"SELECT * FROM lance_hybrid_search('{p}', 'embedding', embed(q), 'text', q, k := k, alpha := alpha)"
            )

    def _secret(self) -> None:
        o = self.lake.options
        endpoint = o["AWS_ENDPOINT_URL"]
        host = endpoint.split("://", 1)[1]
        ssl = "true" if endpoint.startswith("https") else "false"
        self.db.execute(
            "CREATE OR REPLACE SECRET lake (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, URL_STYLE 'path', USE_SSL "
            f"{ssl}, REGION ?)",
            [o["AWS_ACCESS_KEY_ID"], o["AWS_SECRET_ACCESS_KEY"], host, o["AWS_REGION"]],
        )
        # Lance's own object store reads these (it ignores DuckDB secrets' URL style); set for this process only
        os.environ.update(
            {
                "AWS_ENDPOINT_URL": endpoint,
                "AWS_ALLOW_HTTP": "true" if ssl == "false" else "false",
                "AWS_VIRTUAL_HOSTED_STYLE_REQUEST": "false",
                "AWS_ACCESS_KEY_ID": o["AWS_ACCESS_KEY_ID"],
                "AWS_SECRET_ACCESS_KEY": o["AWS_SECRET_ACCESS_KEY"],
                "AWS_REGION": o["AWS_REGION"],
            }
        )

    def _list(self, prefix: str) -> list[str]:
        import pyarrow.fs as pafs

        sel = pafs.FileSelector(f"{self.lake.root}/{prefix}", allow_not_found=True)
        return sorted(i.base_name for i in self.lake.fs.get_file_info(sel) if i.type == pafs.FileType.Directory)

    def refresh(self) -> None:
        """Schema discovery: one view per Delta table and Lance dataset in the bucket."""
        with self.lock:
            for schema in SCHEMAS:
                self.db.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            for name in self._list("delta"):
                path = f"{self.bucket}/delta/{name}"
                self.db.execute(
                    f"CREATE OR REPLACE VIEW {schema_for(name)}.{name} AS SELECT * FROM delta_scan('{path}')"
                )
            lance = []
            for name in self._list("lance"):
                table = name.removesuffix(".lance")
                path = f"{self.bucket}/lance/{name}"
                self.db.execute(f"CREATE OR REPLACE VIEW search.{table} AS SELECT * FROM '{path}'")
                lance.append(table)
            self._obt("search.feat_search" if "feat_search" in lance else None)

    def _obt(self, search_table: str | None) -> None:
        """The OBT views on top of the feature store, one per granularity, plus in-memory copies (obt_cache) so the
        explorer's facet queries don't each re-read Delta. Re-run by refresh()."""
        names = {r[0] for r in self.db.execute("SELECT table_name FROM information_schema.tables "
                                                "WHERE table_schema = 'feature_store'").fetchall()}  # fmt: skip
        if not {"entity_media", "feat_media", "feat_shot", "asset_sheet"} <= names:
            return
        feats = self.db.execute(
            "SELECT DISTINCT e.type, m.feature_group, m.feature_name, bool_or(m.value_num IS NULL) "
            "FROM feature_store.feat_media m JOIN feature_store.entity_media e USING (entity_id) GROUP BY ALL"
        ).fetchall()
        types = [r[0] for r in self.db.execute("SELECT DISTINCT type FROM feature_store.entity_media").fetchall()]
        views = {grain_table(t): entity_view(t, [(g, n, txt) for tt, g, n, txt in feats if tt == t]) for t in types}
        views[ASSETS] = assets_view(search_table)
        self.db.execute("CREATE SCHEMA IF NOT EXISTS obt_cache")
        for name, sql in views.items():
            self.db.execute(f"CREATE OR REPLACE VIEW obt.{name} AS {sql}")
            self.db.execute(f"CREATE OR REPLACE TABLE obt_cache.{name} AS SELECT * FROM obt.{name}")

    def lance_path(self, table: str = "feat_search") -> str:
        return f"{self.bucket}/lance/{table}.lance"

    def catalog(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.db.execute(
                "SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
                f"WHERE table_schema IN ({', '.join(repr(x) for x in SCHEMAS)}) "
                "ORDER BY table_schema, table_name, ordinal_position"
            ).fetchall()
        tables: dict[tuple[str, str], dict[str, Any]] = {}
        for schema, table, column, dtype in rows:
            t = tables.setdefault(
                (schema, table),
                {
                    "schema": schema,
                    "table": table,
                    "format": "lance" if schema == "search" else "view" if schema == "obt" else "delta",
                    "columns": [],
                },
            )
            t["columns"].append({"name": column, "type": dtype})
        return list(tables.values())

    def query(self, sql: str) -> dict[str, Any]:
        try:
            statements = duckdb.extract_statements(sql)
        except duckdb.Error as e:
            raise ValueError(str(e).split("\n")[0][:500]) from e
        if not is_read_only([s.type.name for s in statements]):
            raise ValueError("read-only explorer: only SELECT, WITH, DESCRIBE, SHOW, SUMMARIZE and EXPLAIN")
        start = time.time()
        timer = threading.Timer(TIMEOUT_S, self.db.interrupt)
        with self.lock:
            timer.start()
            try:
                cur = self.db.execute(sql)
                columns = [d[0] for d in cur.description or []]
                rows, truncated = cap_rows(cur.fetchmany(MAX_ROWS + 1))
            except duckdb.InterruptException as e:
                raise ValueError(f"stopped after {TIMEOUT_S} s") from e
            except duckdb.Error as e:
                raise ValueError(str(e).split("\n")[0][:500]) from e
            finally:
                timer.cancel()
        return {"columns": columns, "rows": [list(r) for r in rows], "truncated": truncated,
                "ms": round((time.time() - start) * 1000)}  # fmt: skip

    def history(self, schema: str, table: str) -> list[dict[str, Any]]:
        if schema == "search":
            import lance

            ds = lance.dataset(f"{self.bucket}/lance/{table}.lance", storage_options=self.lake.options or None)
            return [{"version": v["version"], "timestamp": str(v["timestamp"]), "operation": "lance version"}
                    for v in reversed(ds.versions())]  # fmt: skip
        dt = DeltaTable(f"{self.bucket}/delta/{table}", storage_options=self.lake.options or None)
        return [
            {"version": h.get("version"), "timestamp": str(h.get("timestamp")), "operation": h.get("operation"),
             "rows": (h.get("operationMetrics") or {}).get("num_added_rows")}
            for h in dt.history(50)
        ]  # fmt: skip

    def media_path(self, key: str) -> Path:
        if not key.startswith(("raw/", "processed/")) or ".." in key:
            raise ValueError("not a lake media key")
        rows = self.query(
            f"SELECT checksum FROM bronze.brz_media WHERE object_key = '{key.replace(chr(39), '')}' LIMIT 1"
        )
        checksum = rows["rows"][0][0] if rows["rows"] else key.replace("/", "_")
        return self.lake.local_path(key, checksum or key.replace("/", "_"))
