from pathlib import Path
from typing import Any

import pytest

from nonsensical_studio.adapters.llm.judges import ClipJudge, StillJudge
from nonsensical_studio.config import prompt_file
from nonsensical_studio.domain.llm.context import judge_rules


def test_judge_gets_every_active_judge_lesson_and_versions_by_them(tmp_path: Path) -> None:
    lessons = [
        {"id": "a", "rule": "r", "severity_rule": "Extra leg is severity 3.", "roles": ["judge"]},
        {"id": "b", "rule": "r", "severity_rule": "Old rule.", "roles": ["judge"], "status": "retired"},
        {"id": "c", "rule": "thinker only", "roles": ["thinker"]},
    ]
    assert judge_rules(lessons) == ["Extra leg is severity 3."]
    template = prompt_file("judge.md").read_text()
    one = ClipJudge(tmp_path, "", template, judge_rules(lessons))
    prompt = one.prompt(["check"])
    assert "Extra leg is severity 3." in prompt and "(attached image 1)" in prompt
    lessons.append({"id": "d", "rule": "r", "severity_rule": "Fused figure is severity 3.", "roles": ["judge"]})
    assert ClipJudge(tmp_path, "", template, judge_rules(lessons)).version != one.version


def test_still_judge_prompt_is_built_from_still_judge_lessons(lessons: list[dict[str, Any]]) -> None:
    rules = judge_rules(lessons, "still-judge")
    judge = StillJudge(prompt_file("still_judge.md").read_text(), rules)
    prompt = judge.prompt('He said "hi"', "Never show:\n- red armbands")
    assert len(rules) >= 5 and "red insignia" in prompt and "- red armbands" in prompt
    assert "(attached image 1)" in prompt and "(attached image 2)" not in prompt
    assert judge.version.startswith("S-")


def test_still_judge_compares_the_subject_with_the_approved_reference(tmp_path: Path) -> None:
    template = prompt_file("still_judge.md").read_text()
    ref = tmp_path / "subject.png"
    ref.write_bytes(b"dog-a")
    with_ref = StillJudge(template, [], reference=ref)
    prompt = with_ref.prompt("A spy.", "-")
    assert "(attached image 2)" in prompt and "reference picture wins" in prompt
    assert StillJudge(template, []).version != with_ref.version  # no reference -> a different judge
    ref.write_bytes(b"dog-b")
    assert StillJudge(template, [], reference=ref).version != with_ref.version  # new reference -> re-judge


def test_another_model_is_another_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    template = prompt_file("still_judge.md").read_text()
    monkeypatch.setenv("LLM_MODEL", "model-a")
    a = StillJudge(template, []).version
    monkeypatch.setenv("LLM_MODEL", "model-b")
    assert StillJudge(template, []).version != a
