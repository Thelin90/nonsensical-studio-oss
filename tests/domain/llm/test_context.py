from nonsensical_studio.domain.llm.context import (
    role_rules,
    select_exemplars,
    select_lessons,
    shot_summary,
    shot_tags,
    version,
)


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


def test_role_rules_reach_the_thinker() -> None:
    lessons = [
        {"id": "a", "rule": "paint adults", "roles": ["thinker", "still-judge"]},
        {"id": "b", "rule": "old", "roles": ["thinker"], "status": "retired"},
        {"id": "c", "rule": "judge only", "roles": ["judge"]},
    ]
    assert role_rules(lessons, "thinker") == ["paint adults"]
