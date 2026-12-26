from typing import Any

from nonsensical_studio.domain.llm.context import judge_rules


def test_lessons_file_loads_and_feeds_the_judge(lessons: list[dict[str, Any]]) -> None:
    assert all({"id", "rule", "roles"} <= set(x) for x in lessons)
    assert len(judge_rules(lessons)) >= 8


def test_every_lesson_has_a_consumed_role(lessons: list[dict[str, Any]]) -> None:
    consumed = {"thinker", "judge", "still-judge", "script", "packaging"}
    assert all(set(x["roles"]) & consumed for x in lessons)


def test_every_judge_lesson_reaches_the_judge(lessons: list[dict[str, Any]]) -> None:
    """A judge lesson without severity_rule is silently dropped by judge_rules (Stubby, 2026-12-14: three owner
    rules never reached the still judge)."""

    active = [x for x in lessons if x.get("status", "active") == "active"]
    judged = [x for x in active if {"judge", "still-judge"} & set(x["roles"])]
    assert [x["id"] for x in judged if not x.get("severity_rule")] == []


def test_lessons_meet_their_contract(lessons: list[dict[str, Any]]) -> None:
    from nonsensical_studio.domain.project.contract import checked
    from nonsensical_studio.models.llm.contracts import Lesson

    assert checked(lessons, Lesson, "knowledge/lessons.yaml") == lessons
