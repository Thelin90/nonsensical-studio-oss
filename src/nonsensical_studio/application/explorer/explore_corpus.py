"""Explore the whole corpus (docs/data-lake.md, "Explore the corpus"): facets with counts for the one big tables
(sliders, chips, boxes), the rows that pass the filters, and the embedding map with search hits highlighted."""

from typing import Any

from nonsensical_studio.domain.lake.obt import bins, facet_kind, grain_key, group_of, quote, where
from nonsensical_studio.ports.lake.lake_query import LakeQuery

Row = dict[str, Any]
CACHE = "obt_cache"  # in-memory copies made at refresh, so 40 facet queries don't each re-read Delta
ROW_LIMIT = 1000
BINS = 24


def _one(q: LakeQuery, sql: str) -> list[list[Any]]:
    rows: list[list[Any]] = q.query(sql)["rows"]
    return rows


def grains(q: LakeQuery) -> list[str]:
    """The OBT tables that exist (obt_images, obt_videos, obt_assets, ...): the explorer's granularity switch."""
    return sorted(t["table"] for t in q.catalog() if t["schema"] == "obt")


def columns(q: LakeQuery, table: str) -> list[dict[str, str]]:
    t = next((t for t in q.catalog() if t["schema"] == "obt" and t["table"] == table), None)
    return t["columns"] if t else []


SEARCH_K = {"bm25": 200, "ann": 40}  # BM25 returns only real word matches; ANN always returns k, so keep it tight


def search_hits(q: LakeQuery, table: str, key: str, text: str, mode: str) -> dict[str, dict[str, Any]]:
    """{item key: best hit} for a search, with what it matched. BM25 searches words in prompts, lessons, narration
    and review notes, so an item matches through its own note or through its shot's narration and motion prompt.
    ANN searches the pictures by meaning (CLIP image vectors). Each hit keeps its score, kind and text."""
    fn, score = ("ann_images", "_distance") if mode == "ann" else ("bm25", "_score")
    found = q.query(
        f"SELECT ref_id, ref_kind, {score}, coalesce(text, uri) FROM {fn}({quote(text)}, k := {SEARCH_K[mode]})"
    )["rows"]
    items = _one(q, f"SELECT {key}, entity_id, project_id, shot FROM {CACHE}.{table}")
    by_ref: dict[str, list[str]] = {}
    for k, entity, project, shot in items:
        refs = [entity]
        if shot is not None:  # shot-level text (narration line, motion prompt) matches every item of that shot
            refs += [f"{project}/{int(shot):02d}", f"motion/{project}/{int(shot):02d}"]
        for r in refs:
            by_ref.setdefault(r, []).append(k)
    better = (lambda a, b: a < b) if mode == "ann" else (lambda a, b: a > b)
    hits: dict[str, dict[str, Any]] = {}
    for ref_id, ref_kind, value, snippet in found:
        for k in by_ref.get(ref_id, []):
            if k not in hits or better(value, hits[k]["score"]):
                hits[k] = {"score": round(float(value), 4), "via": ref_kind, "text": (snippet or "")[:160]}
    return hits


def facets(q: LakeQuery, table: str, filters: dict[str, dict[str, Any]]) -> Row:
    if table not in grains(q):
        raise ValueError(f"no OBT table {table}")
    level = table
    cols = columns(q, table)
    if not cols:
        return {"level": level, "total": 0, "count": 0, "facets": [], "rows": [], "columns": [], "sql": ""}
    names = {c["name"] for c in cols}
    key = grain_key(names)
    src = f"{CACHE}.{table}"
    filters = dict(filters)
    search = filters.pop("_search", None) or {}
    wanted, mode = (search.get("text") or "").strip(), "ann" if search.get("mode") == "ann" else "bm25"
    hits = search_hits(q, table, key, wanted, mode) if wanted else {}
    if wanted:
        filters[key] = {"in": sorted(hits)}  # the search becomes a plain filter on the matched items
    cond = where(filters, names, key)
    total, count = _one(q, f"SELECT count(*), count(*) FILTER (WHERE {cond}) FROM {src}")[0]
    out = []
    for c in cols:
        name, sql_type = c["name"], c["type"]
        col = '"' + name.replace('"', '""') + '"'
        text = "VARCHAR" in sql_type.upper()
        is_array = f"CASE WHEN json_valid({col}) THEN json_type({col}) END = 'ARRAY'"
        stats = f", max(length({col})), count(*) FILTER (WHERE {is_array}) = count({col})" if text else ""
        distinct, nulls, *more = _one(q, f"SELECT count(DISTINCT {col}), count(*) - count({col}){stats} FROM {src}")[0]
        kind = facet_kind(name, sql_type, distinct, int(more[0] or 0) if more else 0, bool(more and more[1]))
        if kind is None or distinct == 0:
            continue
        others = where(filters, names, key, skip=name)  # a facet counts as if its own filter were off
        facet: Row = {"column": name, "type": sql_type, "kind": kind, "group": group_of(name), "nulls": nulls}
        if kind == "range":
            lo, hi = _one(q, f"SELECT min({col})::DOUBLE, max({col})::DOUBLE FROM {src}")[0]
            edges = bins(lo, hi, BINS)
            width = (hi - lo) or 1
            hist = _one(
                q,
                f"SELECT least(floor(({col} - {lo}) / {width} * {BINS}), {BINS - 1})::INT AS b, count(*), "
                f"count(*) FILTER (WHERE {others}) FROM {src} WHERE {col} IS NOT NULL GROUP BY 1 ORDER BY 1",
            )
            total_h, kept_h = [0] * BINS, [0] * BINS
            for b, n, k in hist:
                total_h[b], kept_h[b] = n, k
            facet.update({"min": lo, "max": hi, "edges": edges, "total": total_h, "kept": kept_h,
                          "integer": sql_type.upper() in ("BIGINT", "INTEGER")})  # fmt: skip
        elif kind == "tags":
            facet["values"] = [
                {"value": v, "total": n, "kept": k}
                for v, n, k in _one(
                    q,
                    f"SELECT t, count(*), count(*) FILTER (WHERE kept) FROM (SELECT unnest(from_json({col}, "
                    f"'[\"VARCHAR\"]')) AS t, ({others}) AS kept FROM {src} WHERE {col} IS NOT NULL) GROUP BY 1 "
                    "ORDER BY 2 DESC LIMIT 60",
                )
            ]
        elif kind == "chips":
            facet["values"] = [
                {"value": v, "total": n, "kept": k}
                for v, n, k in _one(
                    q,
                    f"SELECT {col}, count(*), count(*) FILTER (WHERE {others}) FROM {src} GROUP BY 1 "
                    "ORDER BY 2 DESC, 1 LIMIT 60",
                )
            ]
        out.append(facet)
    order = f"project_id, shot, {key}" if {"project_id", "shot"} <= names else key
    shown = f"SELECT * FROM obt.{table}\nWHERE {cond}\nORDER BY {order}\nLIMIT {ROW_LIMIT}"
    result = q.query(shown.replace(f"obt.{table}", src, 1))
    rows = result["rows"]
    info = None
    if wanted:
        i = result["columns"].index(key)
        rows = sorted(rows, key=lambda r: hits[r[i]]["score"] * (1 if mode == "ann" else -1))
        kept = [hits[r[i]] for r in rows]
        via: dict[str, int] = {}
        for h in kept:
            via[h["via"]] = via.get(h["via"], 0) + 1
        info = {"text": wanted, "mode": mode, "matched": len(hits), "kept": len(kept), "via": via, "hits": hits}
        fn = "ann_images" if mode == "ann" else "bm25"
        order_by = "distance" if mode == "ann" else "score"
        shown = f"-- search: {fn}('{wanted}') matched {len(hits)} items, sorted by {order_by}\n{shown}"
    return {"level": level, "total": total, "count": count, "facets": out, "columns": result["columns"],
            "rows": rows, "sql": shown + ";", "search": info}  # fmt: skip


def embedding_map(q: LakeQuery, table: str, filters: dict[str, dict[str, Any]], search: str | None) -> Row:
    """Map points joined with one granularity's OBT (project, verdicts) and whether they pass its filters; points
    of another granularity come back with passes = NULL."""
    if not any(t["table"] == "feat_embedding_map" for t in q.catalog()):
        return {"points": [], "note": "No embedding map yet: run `just lake` (it embeds with CLIP, then lays out)."}
    if table not in grains(q):
        raise ValueError(f"no OBT table {table}")
    names = {c["name"] for c in columns(q, table)}
    key = grain_key(names)
    cond = where(filters, names, key) if names else "true"
    pick = [c for c in ("project_id", "type", "kind", "shot", "seed", "is_picked", "review__label",
                        "claude_judge__passed", "gate_rules__passed") if c in names]  # fmt: skip
    extra = "".join(f', e."{c}"' for c in pick)
    joined = (
        f"SELECT m.ref_id, m.ref_kind, m.uri, m.text, m.modality, m.x, m.y, m.cluster, m.cluster_size, "
        f"m.cluster_label{extra}, CASE WHEN e.entity_id IS NULL THEN NULL ELSE ({cond}) END AS passes "
        f"FROM feature_store.feat_embedding_map m LEFT JOIN {CACHE}.{table} e ON e.entity_id = m.ref_id"
    )
    result = q.query(joined)
    points = [dict(zip(result["columns"], r, strict=True)) for r in result["rows"]]
    hits: dict[str, float] = {}
    if search and search.strip():
        text = quote(search.strip())  # nearest of each modality, since each has its own map
        for fn in ("ann_images", "ann"):
            found = q.query(f"SELECT ref_id, ref_kind, _distance FROM {fn}({text}, k := 20)")
            hits.update({f"{r[0]}|{r[1]}": r[2] for r in found["rows"]})
    for p in points:
        p["distance"] = hits.get(f"{p['ref_id']}|{p['ref_kind']}")
    return {"points": points, "hits": len(hits)}
