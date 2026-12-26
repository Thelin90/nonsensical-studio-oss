from nonsensical_studio.domain.llm.context import (
    role_rules,
    shot_summary,
    shot_tags,
    version,
)


def test_shot_tags() -> None:
    tags = shot_tags("He fed it with a dropper.", "the farmer squeezes the dropper", "subject missing a leg")
    assert {"tool_to_target", "person_near_camera", "fragile_subject"} <= set(tags)
    assert "crowd" not in tags
    assert shot_tags("an animal lost his hat", "slow camera push-in") == []  # "his" and "camera" are not signals


def test_shot_summary_compacts_history() -> None:
    takes = [
        {"problems": ["barely moves (motion 0.02)"]},
        {"problems": ["barely moves (motion 0.03)"]},
        {"judge_categories": ["missing_action"], "by": "human", "note": "dropper never reaches the mouth"},
    ]
    s = shot_summary(takes)
    assert s.startswith("3 takes") and "barely moves x2" in s and "dropper never reaches the mouth" in s


def test_version_is_content_hash() -> None:
    assert version("clip", "rev1") == version("clip", "rev1") != version("clip", "rev2")


def test_role_rules_reach_the_thinker() -> None:
    lessons = [
        {"id": "a", "rule": "paint adults", "roles": ["thinker", "still-judge"]},
        {"id": "b", "rule": "old", "roles": ["thinker"], "status": "retired"},
        {"id": "c", "rule": "judge only", "roles": ["judge"]},
    ]
    assert role_rules(lessons, "thinker") == ["paint adults"]
