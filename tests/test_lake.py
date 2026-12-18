from pathlib import Path

from domain.context import select_exemplars, select_lessons, shot_summary, shot_tags, version
from domain.retention import purge_plan, retire
from domain.scd import as_of, current, scd1, scd2

KEY = ("media_id",)


def test_scd2_opens_closes_and_skips_unchanged() -> None:
    t = scd2([], [{"media_id": "a", "label": "shape_change"}], KEY, "t1")
    assert len(t) == 1 and t[0]["is_current"] and t[0]["valid_from"] == "t1"
    assert scd2(t, [{"media_id": "a", "label": "shape_change"}], KEY, "t2") == t  # same hash: nothing written
    t2 = scd2(t, [{"media_id": "a", "label": "good"}], KEY, "t3")  # a correction closes the old row
    assert [(r["label"], r["is_current"], r["valid_to"]) for r in t2] == [
        ("shape_change", False, "t3"),
        ("good", True, None),
    ]
    assert current(t2) == [{"media_id": "a", "label": "good"}]
    assert [r["label"] for r in as_of(t2, "t2")] == ["shape_change"]  # point in time: the label before the fix


def test_scd2_close_missing() -> None:
    t = scd2([], [{"media_id": "a"}, {"media_id": "b"}], KEY, "t1")
    t = scd2(t, [{"media_id": "a"}], KEY, "t2", close_missing=True)
    assert {r["media_id"]: r["is_current"] for r in t} == {"a": True, "b": False}


def test_scd1_overwrites_and_reports_change() -> None:
    new, changed = scd1([{"k": 1, "v": "x"}], [{"k": 1, "v": "y"}], ("k",))
    assert new == [{"k": 1, "v": "y"}] and changed
    assert scd1(new, [{"k": 1, "v": "y"}], ("k",)) == (new, False)


def test_shot_tags() -> None:
    tags = shot_tags("He fed Mike with an eyedropper.", "the farmer squeezes the dropper", "headless subject")
    assert {"tool_to_target", "person_near_camera", "fragile_subject"} <= set(tags)
    assert "crowd" not in tags
    assert shot_tags("a chicken lost his head", "slow camera push-in") == []  # "his" and "camera" are not signals


LESSONS = [
    {"id": "global", "rule": "x" * 10, "roles": ["thinker"], "tags": []},
    {"id": "tool", "rule": "tool at target", "roles": ["thinker"], "tags": ["tool_to_target"]},
    {"id": "crowd", "rule": "few people", "roles": ["thinker"], "tags": ["crowd"]},
    {"id": "judge", "rule": "legs", "roles": ["judge"], "tags": []},
    {"id": "old", "rule": "retired", "roles": ["thinker"], "tags": [], "status": "retired"},
]


def test_select_lessons_curates_by_role_tags_and_status() -> None:
    assert [x["id"] for x in select_lessons(LESSONS, ["tool_to_target"], "thinker")] == ["global", "tool"]
    assert [x["id"] for x in select_lessons(LESSONS, [], "judge")] == ["judge"]


def test_select_lessons_cap() -> None:
    many = [{"id": str(i), "rule": "r" * 300, "roles": ["judge"], "tags": []} for i in range(20)]
    assert len(select_lessons(many, [], "judge")) == 5  # 1,500 characters / 300


LABELS = [
    {"entity_id": "v1", "shot_id": "m/01", "label": "shape_change", "status": "confirmed", "sheet_uri": "s1"},
    {"entity_id": "v2", "shot_id": "m/01", "label": "head_regrowth", "status": "pending", "sheet_uri": "s2"},
    {"entity_id": "v3", "shot_id": "m/01", "label": "good", "status": "confirmed", "sheet_uri": "s3"},
    {"entity_id": "v4", "shot_id": "m/02", "label": "frozen", "status": "confirmed", "sheet_uri": "s4"},
]


def test_exemplars_confirmed_only_same_shot_never_self() -> None:
    assert [r["entity_id"] for r in select_exemplars(LABELS, "m/01")] == ["v1", "v3"]  # v2 is pending: never shown
    assert [r["entity_id"] for r in select_exemplars(LABELS, "m/01", exclude="v1")] == ["v3"]  # leave-one-out


def test_shot_summary_compacts_history() -> None:
    takes = [
        {"problems": ["barely moves (motion 0.02)"]},
        {"problems": ["barely moves (motion 0.03)"]},
        {"judge_categories": ["missing_action"], "by": "human", "note": "dropper never reaches neck"},
    ]
    s = shot_summary(takes)
    assert s.startswith("3 takes") and "barely moves x2" in s and "dropper never reaches neck" in s


def test_version_is_content_hash() -> None:
    assert version("clip", "rev1") == version("clip", "rev1") != version("clip", "rev2")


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


def test_budget_stops_at_half_of_free_tier() -> None:
    import pytest

    from domain.budget import GB, OverBudget, check

    assert check({"class_a": 10}, "class_a") == []
    assert check({"class_a": 400_001}, "class_a")  # warning past 40%
    with pytest.raises(OverBudget):
        check({"class_a": 500_000}, "class_a")
    with pytest.raises(OverBudget):
        check({"stored_bytes": 5 * GB}, "class_a", add_bytes=1)  # 5 GB is our cap, half of the free 10


def test_history_rebuilds_versions_in_order() -> None:
    from domain.scd import history

    rows = history([("t1", {"prompt_id": "m/01", "text": "walks"}), ("t2", {"prompt_id": "m/01", "text": "wind"})])
    assert [(r["text"], r["valid_to"], r["is_current"]) for r in rows] == [("walks", "t2", False), ("wind", None, True)]


def test_lake_keeps_columns_missing_from_the_first_row(tmp_path: Path) -> None:
    from adapters.delta_lance_lake import DeltaLanceLake

    lake = DeltaLanceLake(str(tmp_path))
    lake.write("t", [{"id": "still"}, {"id": "take", "seed": 2}])
    assert {r["id"]: r.get("seed") for r in lake.read("t")} == {"still": None, "take": 2}


def test_scd2_compares_stored_data_not_stored_hash() -> None:
    t = scd2([], [{"media_id": "a", "seed": 2}], KEY, "t1")
    t[0].pop("seed")  # the column was lost on write, but row_hash still includes it
    t2 = scd2(t, [{"media_id": "a", "seed": 2}], KEY, "t2")
    assert current(t2) == [{"media_id": "a", "seed": 2}]
    assert scd2([{**t2[-1], "extra": None}], [{"media_id": "a", "seed": 2}], KEY, "t3")[-1]["valid_from"] == "t2"
