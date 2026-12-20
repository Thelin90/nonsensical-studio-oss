"""One big tables (OBT): SQL views on top of the feature store, run on the spot by the explorer (docs/data-lake.md,
"Explore the corpus"). One view per granularity: obt.obt_images, obt.obt_videos, obt.obt_assets (later obt_clips,
obt_audios, from the entity type), one wide row per item with every feature as a column. Plus the filter rules the
explorer's sliders and chips compile to."""

import math
from typing import Any

Row = dict[str, Any]

SEP = "__"  # feature columns are <feature_group>__<feature_name>
ASSETS = "obt_assets"


def grain_table(entity_type: str) -> str:
    """obt_<type>s: image -> obt_images, video -> obt_videos, later clip -> obt_clips, audio -> obt_audios."""
    return f"obt_{entity_type}s"


def grain_key(columns: set[str]) -> str:
    return "asset_id" if "asset_id" in columns else "entity_id"


HIDDEN = {"uri", "sheet_uri", "ends_uri", "checksum", "take_key", "still_uri"}  # shown as media, never filtered
LONG_TEXT = 60  # longer values are prose: a "contains" box, not chips
CHIPS_MAX = 40  # a text column with at most this many distinct values gets chips; more gets a "contains" box
NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE", "DECIMAL", "UBIGINT")


def _col(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def entity_view(entity_type: str, features: list[tuple[str, str, bool]]) -> str:
    """SQL for obt_<type>s: entity_media + its shot + its sheet, and one column per feature (group__name), numeric
    or text. features: (group, name, is_text) that exist for this type."""
    cols = [
        f"{'any_value(m.value_text)' if is_text else 'max(m.value_num)'} FILTER (WHERE m.feature_group = "
        f"{quote(g)} AND m.feature_name = {quote(n)}){'' if is_text else '::DOUBLE'} AS {_col(g + SEP + n)}"
        for g, n, is_text in sorted(features)
    ]
    return (
        "SELECT e.entity_id, e.project_id, e.kind, e.type, e.shot, e.seed, e.frames, e.prompt_source, e.prompt_text, "
        "e.still_media_id, CASE WHEN e.kind = 'take' THEN s.picked_entity_id IS NOT DISTINCT FROM e.entity_id END "
        "AS is_picked, s.final_entity_id IS NOT DISTINCT FROM e.entity_id AS in_short, "
        "CASE WHEN s.final_entity_id = e.entity_id THEN s.picked_by END AS picked_by, "
        "CASE WHEN s.final_entity_id = e.entity_id THEN s.pick_note END AS pick_note, "
        "s.line AS shot_line, s.tags AS shot_tags, round(e.bytes / 1e6, 3) AS mb, e.uri, a.sheet_uri"
        + "".join(", " + c for c in cols)
        + " FROM feature_store.entity_media e"
        " LEFT JOIN feature_store.feat_shot s ON s.project_id = e.project_id AND s.shot = e.shot"
        " LEFT JOIN feature_store.asset_sheet a ON a.entity_id = e.entity_id"
        " LEFT JOIN feature_store.feat_media m ON m.entity_id = e.entity_id"
        f" WHERE e.type = {quote(entity_type)} GROUP BY ALL"
    )


def assets_view(search_table: str | None) -> str:
    """SQL for obt_assets: one row per derived file (contact sheet, first/last frames; later clips cut from a
    video), asset_id = the file's lake key, with its parent entity's key facts."""
    embedded = (
        f"x.uri IN (SELECT uri FROM {search_table} WHERE embedding IS NOT NULL)" if search_table else "NULL::BOOLEAN"
    )
    return (
        "SELECT x.uri AS asset_id, e.project_id, x.asset_kind, x.entity_id, e.kind AS entity_kind, e.shot, e.seed, "
        f"s.picked_entity_id IS NOT DISTINCT FROM x.entity_id AS is_picked, {embedded} AS embedded, x.group_version, "
        "x.uri FROM (SELECT entity_id, 'sheet' AS asset_kind, sheet_uri AS uri, group_version "
        "FROM feature_store.asset_sheet WHERE sheet_uri IS NOT NULL UNION ALL "
        "SELECT entity_id, 'ends', ends_uri, group_version FROM feature_store.asset_sheet "
        "WHERE ends_uri IS NOT NULL) x "
        "JOIN feature_store.entity_media e ON e.entity_id = x.entity_id "
        "LEFT JOIN feature_store.feat_shot s ON s.project_id = e.project_id AND s.shot = e.shot"
    )


# ---------- filters: what the sliders, chips and boxes compile to ----------


def quote(v: Any) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)) and math.isfinite(v):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def ident(col: str, columns: set[str]) -> str:
    if col not in columns:
        raise ValueError(f"unknown column: {col}")
    return '"' + col.replace('"', '""') + '"'


def where(filters: dict[str, dict[str, Any]], columns: set[str], key: str, skip: str | None = None) -> str:
    """SQL condition for the filters, each column checked against the table's columns.
    {"col": {"min": 0.2, "max": 0.9}} a slider; {"col": {"in": ["take", null]}} chips; {"col": {"contains": "wing"}};
    {"_search": {"text": "...", "mode": "bm25" | "ann"}} keeps rows whose entity the search returns.
    skip: leave this column's own filter out (a facet's counts should show what moving it would give)."""
    parts = []
    for col, f in filters.items():
        if col == skip:
            continue
        if col == "_search":
            q = (f.get("text") or "").strip()
            if q:
                fn = "ann_images" if f.get("mode") == "ann" else "bm25"  # meaning search looks at the pictures
                ref = "entity_id" if "entity_id" in columns else key
                parts.append(f'"{ref}" IN (SELECT ref_id FROM {fn}({quote(q)}, k := 500))')
            continue
        c = ident(col, columns)
        if "min" in f or "max" in f:
            if f.get("min") is not None:
                parts.append(f"{c} >= {quote(float(f['min']))}")
            if f.get("max") is not None:
                parts.append(f"{c} <= {quote(float(f['max']))}")
        if "in" in f:
            values = f["in"]
            if not values:
                parts.append("false")
                continue
            some = [v for v in values if v is not None]
            ors = [f"{c} IN ({', '.join(quote(v) for v in some)})"] if some else []
            if len(some) < len(values):
                ors.append(f"{c} IS NULL")
            parts.append("(" + " OR ".join(ors) + ")")
        if f.get("has"):  # tags: any of these items in a JSON list column
            items = ", ".join(quote(v) for v in f["has"])
            parts.append(f"list_has_any(from_json({c}, '[\"VARCHAR\"]'), [{items}])")
        if f.get("contains"):
            parts.append(f"CAST({c} AS VARCHAR) ILIKE {quote('%' + str(f['contains']) + '%')}")
    return " AND ".join(parts) or "true"


def facet_kind(column: str, sql_type: str, distinct: int, max_len: int = 0, is_list: bool = False) -> str | None:
    """How the explorer filters a column: 'range' (slider), 'chips', 'tags' (one chip per list item), 'text'
    (contains), or None (not filterable). Long text (prompts, reasons, notes) is searched, never chipped."""
    if column in HIDDEN:
        return None
    t = sql_type.upper()
    if t == "BOOLEAN":
        return "chips"
    if t.startswith(NUMERIC):
        return "chips" if distinct <= 2 else "range"
    if is_list:
        return "tags"
    return "chips" if distinct <= CHIPS_MAX and max_len <= LONG_TEXT else "text"


def bins(lo: float, hi: float, n: int = 24) -> list[float]:
    """n + 1 equal-width edges from lo to hi (one bin when every value is the same)."""
    if hi <= lo:
        return [lo, lo]
    step = (hi - lo) / n
    return [lo + i * step for i in range(n)] + [hi]


def group_of(column: str) -> str:
    """Facet panel section: the feature group for feature columns, else 'entity'."""
    return column.split(SEP, 1)[0] if SEP in column else ""
