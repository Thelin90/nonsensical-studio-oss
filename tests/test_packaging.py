def test_estimate_seconds_uses_narrator_pace() -> None:
    from domain.packaging import estimate_seconds

    assert estimate_seconds("word " * 102, 2.92) == 34.9
    assert estimate_seconds("word " * 102, 2.44) == 41.8


def test_role_rules_reach_the_thinker() -> None:
    from domain.context import role_rules

    lessons = [
        {"id": "a", "rule": "paint adults", "roles": ["thinker", "still-judge"]},
        {"id": "b", "rule": "old", "roles": ["thinker"], "status": "retired"},
        {"id": "c", "rule": "judge only", "roles": ["judge"]},
    ]
    assert role_rules(lessons, "thinker") == ["paint adults"]


def test_every_lesson_has_a_consumed_role() -> None:
    from pathlib import Path

    import yaml

    consumed = {"thinker", "judge", "still-judge", "script", "packaging"}
    lessons = yaml.safe_load((Path(__file__).parents[1] / "knowledge" / "lessons.yaml").read_text())
    assert all(set(x["roles"]) & consumed for x in lessons)


def test_every_judge_lesson_reaches_the_judge() -> None:
    """A judge lesson without severity_rule is silently dropped by judge_rules (Stubby, 2026-12-14: three owner
    rules never reached the still judge)."""
    from pathlib import Path

    import yaml

    lessons = yaml.safe_load((Path(__file__).parents[1] / "knowledge" / "lessons.yaml").read_text())
    active = [x for x in lessons if x.get("status", "active") == "active"]
    judged = [x for x in active if {"judge", "still-judge"} & set(x["roles"])]
    assert [x["id"] for x in judged if not x.get("severity_rule")] == []


def test_qwen_json_missing_comma_is_repaired() -> None:
    from adapters.qwen_vl import loads_lenient

    assert loads_lenient('{\n "passed": false\n "categories": ["a"]\n}') == {"passed": False, "categories": ["a"]}
