"""Everything about one entity or asset, for the explorer's Inspector (docs/data-lake.md, "Explore and query"):
the media, what made it (exact prompt, seed, still), its lineage, its features and its history."""

from typing import Any

from nonsensical_studio.domain.lake.catalog import changed_words
from nonsensical_studio.ports import LakeQuery

Row = dict[str, Any]


def _rows(q: LakeQuery, sql: str, *args: str) -> list[Row]:
    safe = [a.replace("'", "''") for a in args]
    result = q.query(sql.format(*[f"'{a}'" for a in safe]))
    return [dict(zip(result["columns"], r, strict=True)) for r in result["rows"]]


def resolve(q: LakeQuery, ident: str) -> Row | None:
    """A media row from a media id, entity id, asset id (x#sheet), lake key (raw/..., processed/...) or ref id."""
    sql = "SELECT * FROM bronze.brz_media WHERE is_current AND (media_id = {0} OR object_key = {0}) LIMIT 1"
    return next(iter(_rows(q, sql, ident.removesuffix("#sheet"))), None)


def inspect(q: LakeQuery, ident: str) -> Row:
    media = resolve(q, ident)
    if media is None:
        return {"found": False, "id": ident}
    mid = media["media_id"]
    out: Row = {"found": True, "media": media}

    if pid := media.get("prompt_id"):  # what made it
        sql = "SELECT text, valid_from FROM bronze.brz_prompt WHERE prompt_id = {0} AND prompt_version = {1} LIMIT 1"
        exact = next((r["text"] for r in _rows(q, sql, pid, media["prompt_version"] or "")), None)
        sql = "SELECT text FROM feature_store.feat_prompt WHERE prompt_id = {0}"
        current = next((r["text"] for r in _rows(q, sql, pid)), None)
        sql = ("SELECT prompt_version, valid_from, valid_to, is_current, text FROM bronze.brz_prompt "
               "WHERE prompt_id = {0} ORDER BY valid_from")  # fmt: skip
        out["prompt"] = {"id": pid, "text": exact, "source": media.get("prompt_source"), "current": current,
                         "changed": changed_words(exact, current) if exact and current and exact != current else None,
                         "versions": _rows(q, sql, pid)}  # fmt: skip
    if media.get("still_media_id"):
        out["still"] = resolve(q, media["still_media_id"])

    # lineage: parent, children (assets), siblings (other takes of the shot)
    if media.get("parent_media_id"):
        out["parent"] = resolve(q, media["parent_media_id"])
    out["assets"] = _rows(q, "SELECT media_id, kind, object_key FROM bronze.brz_media WHERE is_current AND live "
                          "AND parent_media_id = {0} ORDER BY kind", mid)  # fmt: skip
    if media.get("shot") is not None and media.get("kind") == "take":
        out["siblings"] = _rows(
            q,
            "SELECT e.entity_id AS media_id, e.uri AS object_key, e.seed, e.prompt_source, "
            "e.entity_id = s.picked_entity_id AS picked FROM feature_store.entity_media e "
            "LEFT JOIN feature_store.feat_shot s ON s.project_id = e.project_id AND s.shot = e.shot "
            "WHERE e.kind = 'take' AND e.project_id = {0} AND e.shot = CAST({1} AS INTEGER) ORDER BY e.entity_id",
            media["project_id"], str(media["shot"]),
        )  # fmt: skip

    # data: features with their group's current version, label and bronze history
    key = media["parent_media_id"] if media.get("kind") in ("sheet", "ends") else mid
    out["features"] = _rows(
        q,
        "SELECT m.feature_group, m.feature_name, m.value_num, m.value_text, m.group_version, "
        "g.group_version AS current_version, g.producer, g.model_ids FROM feature_store.feat_media m "
        "LEFT JOIN feature_store.feat_group g USING (feature_group) WHERE m.entity_id = {0} "
        "ORDER BY m.feature_group, m.feature_name", key,
    )  # fmt: skip
    out["labels"] = _rows(q, 'SELECT category, note, "by", status, valid_from, valid_to, is_current FROM '
                          "bronze.brz_label WHERE media_id = {0} ORDER BY valid_from", key)  # fmt: skip
    out["history"] = _rows(q, "SELECT valid_from, valid_to, live, stored, pinned, live_reason, checksum FROM "
                           "bronze.brz_media WHERE media_id = {0} ORDER BY valid_from", mid)  # fmt: skip
    return out
