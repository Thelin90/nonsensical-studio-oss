import numpy as np
import pytest

from domain.embedding_map import build_map, choose_k, kmeans, tsne
from domain.obt import assets_view, entity_view, facet_kind, grain_key, grain_table, where


def _blobs(n: int = 20, dims: int = 16) -> np.ndarray:
    rng = np.random.default_rng(0)
    centres = np.eye(dims)[:3] * 5
    x = np.vstack([c + rng.normal(0, 0.1, (n, dims)) for c in centres])
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def test_kmeans_and_choose_k_find_three_blobs() -> None:
    x = _blobs()
    labels = choose_k(x)
    assert len(set(labels.tolist())) == 3
    assert all(len(set(labels[i * 20 : (i + 1) * 20].tolist())) == 1 for i in range(3))
    assert (kmeans(x, 3) == kmeans(x, 3)).all()  # seeded


def test_tsne_keeps_blobs_apart_and_is_reproducible() -> None:
    x = _blobs()
    y = tsne(x, perplexity=10)
    d = ((y[:, None] - y[None]) ** 2).sum(2)
    np.fill_diagonal(d, np.inf)
    blob = np.repeat(np.arange(3), 20)
    assert (blob[d.argmin(1)] == blob).all()  # every point's nearest 2D neighbour is from its own blob
    assert (choose_k(y / np.abs(y).max()) >= 0).all()
    assert np.allclose(y, tsne(x, perplexity=10))


def test_build_map_splits_modalities_and_names_image_clusters() -> None:
    x = _blobs(8)
    rows = [{"ref_id": f"e{i}", "ref_kind": "contact_sheet", "uri": f"processed/{i}.webp", "embedding": v.tolist()}
            for i, v in enumerate(x)]  # fmt: skip
    names = [{"ref_id": "p", "ref_kind": "motion", "text": "a calm walk", "embedding": x[0].tolist()}]
    out = build_map(rows + names, names)
    assert {r["modality"] for r in out} == {"image", "text"}
    image = [r for r in out if r["modality"] == "image"]
    assert len(image) == 24 and len({r["cluster"] for r in image}) == 3
    assert all(r["cluster_label"] == "a calm walk" for r in image)
    assert all(-1 <= r["x"] <= 1 and -1 <= r["y"] <= 1 for r in out)


def test_obt_views_run_on_the_feature_store() -> None:
    import duckdb

    db = duckdb.connect()
    db.execute("CREATE SCHEMA feature_store")
    db.execute(
        "CREATE TABLE feature_store.entity_media AS SELECT * FROM (VALUES "
        "('p/t1.mp4','p','take','video',1,2,85,'recorded','walks',NULL,2000000,'raw/t1.mp4'),"
        "('p/s1.png','p','still','image',1,NULL,NULL,NULL,NULL,NULL,1000000,'raw/s1.webp')) "
        "t(entity_id,project_id,kind,type,shot,seed,frames,prompt_source,prompt_text,still_media_id,bytes,uri)"
    )
    db.execute(
        "CREATE TABLE feature_store.feat_shot AS SELECT 'p' project_id, 1 shot, 'Mike walks' line, "
        "'[\"walk\"]' tags, 'p/t1.mp4' picked_entity_id, 'p/t1.mp4' final_entity_id, 'owner-by-eye' picked_by, "
        "'liked it' pick_note"
    )
    db.execute(
        "CREATE TABLE feature_store.asset_sheet AS SELECT 'p/t1.mp4' entity_id, 'processed/t1.sheet.webp' "
        "sheet_uri, 'processed/t1.ends.webp' ends_uri, 'v1' group_version"
    )
    db.execute("CREATE TABLE feature_store.feat_media AS SELECT * FROM (VALUES "
               "('p/t1.mp4','clip_drift','drift',0.9,NULL),('p/t1.mp4','review','label',NULL,'bad')) "
               "t(entity_id,feature_group,feature_name,value_num,value_text)")  # fmt: skip
    videos = db.execute(entity_view("video", [("clip_drift", "drift", False), ("review", "label", True)])).fetchall()
    cols = [d[0] for d in db.description]
    row = dict(zip(cols, videos[0], strict=True))
    assert len(videos) == 1 and row["clip_drift__drift"] == 0.9 and row["review__label"] == "bad"
    assert row["in_short"] is True and row["picked_by"] == "owner-by-eye" and row["pick_note"] == "liked it"
    assert row["is_picked"] is True and row["mb"] == 2.0 and row["sheet_uri"] == "processed/t1.sheet.webp"
    images = db.execute(entity_view("image", [])).fetchall()
    assert len(images) == 1 and images[0][cols.index("is_picked")] is None
    assets = db.execute(assets_view(None)).fetchall()
    assert sorted(a[2] for a in assets) == ["ends", "sheet"] and all(a[7] is True for a in assets)


def test_where_compiles_filters_and_rejects_unknown_columns() -> None:
    cols = {"entity_id", "kind", "clip_drift__drift", "prompt_text", "project_id"}
    sql = where(
        {"clip_drift__drift": {"min": 0.8, "max": 1}, "kind": {"in": ["take", None]},
         "prompt_text": {"contains": "o'k"}, "_search": {"text": "wing", "mode": "ann"}},
        cols, "entity_id",
    )  # fmt: skip
    assert '"clip_drift__drift" >= 0.8' in sql and '"clip_drift__drift" <= 1.0' in sql
    assert '("kind" IN (\'take\') OR "kind" IS NULL)' in sql
    assert "ILIKE '%o''k%'" in sql
    assert "\"entity_id\" IN (SELECT ref_id FROM ann_images('wing', k := 500))" in sql
    assert where({"kind": {"in": []}}, cols, "entity_id") == "false"
    assert where({"kind": {"in": ["take"]}}, cols, "entity_id", skip="kind") == "true"
    with pytest.raises(ValueError):
        where({"x; drop": {"min": 1}}, cols, "entity_id")


def test_facet_kind() -> None:
    assert facet_kind("clip_drift__drift", "DOUBLE", 70) == "range"
    assert facet_kind("gate_rules__passed", "DOUBLE", 2) == "chips"
    assert facet_kind("kind", "VARCHAR", 4) == "chips"
    assert facet_kind("prompt_text", "VARCHAR", 90) == "text"
    assert facet_kind("uri", "VARCHAR", 300) is None
    assert facet_kind("claude_judge__reasons", "VARCHAR", 20, max_len=900) == "text"
    assert facet_kind("claude_judge__categories", "VARCHAR", 9, max_len=40, is_list=True) == "tags"
    sql = where({"claude_judge__categories": {"has": ["limb_loss"]}}, {"claude_judge__categories"}, "entity_id")
    assert sql == "list_has_any(from_json(\"claude_judge__categories\", '[\"VARCHAR\"]'), ['limb_loss'])"


def test_grain_tables() -> None:
    assert [grain_table(t) for t in ("image", "video", "clip")] == ["obt_images", "obt_videos", "obt_clips"]
    assert grain_key({"asset_id", "entity_id"}) == "asset_id" and grain_key({"entity_id"}) == "entity_id"
