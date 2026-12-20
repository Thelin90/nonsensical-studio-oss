from nonsensical_studio.domain.lake.retention import purge_plan, retire

MEDIA = [
    {"media_id": "take", "layer": "raw", "parent_media_id": None, "pinned": False, "live": True, "stored": True},
    {
        "media_id": "sheet",
        "layer": "processed",
        "parent_media_id": "take",
        "pinned": False,
        "live": True,
        "stored": True,
    },
    {"media_id": "still", "layer": "raw", "parent_media_id": None, "pinned": True, "live": True, "stored": True},
    {"media_id": "gone", "layer": "raw", "parent_media_id": None, "pinned": False, "live": False, "stored": False},
]


def test_retire_cascades_and_refuses_pinned() -> None:
    rows, refused = retire(MEDIA, ["take", "still"], "budget")
    by = {r["media_id"]: r for r in rows}
    assert not by["take"]["live"] and not by["sheet"]["live"] and by["still"]["live"]
    assert refused == ["still"] and by["take"]["live_reason"] == "budget"


def test_purge_plan_only_retired_and_stored() -> None:
    rows, _ = retire(MEDIA, ["take"], "budget")
    assert sorted(purge_plan(rows)) == ["sheet", "take"]  # "gone" is already deleted: purging is idempotent
