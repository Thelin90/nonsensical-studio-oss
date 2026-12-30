from pathlib import Path
from typing import Any

import pytest

from nonsensical_studio.adapters.llm import judges
from nonsensical_studio.adapters.llm.judges import ClipJudge, StillJudge
from nonsensical_studio.adapters.llm.llm import MAX_ANSWER
from nonsensical_studio.config import prompt_file
from nonsensical_studio.domain.llm.context import judge_rules
from nonsensical_studio.domain.llm.judge_schema import SHORT_WHAT
from nonsensical_studio.domain.stills.still_judge import STILL_CATEGORIES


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
    assert len(rules) >= 5 and "insignia or armbands of the wrong colour" in prompt and "- red armbands" in prompt
    assert "(attached image 1)" in prompt and "(attached image 2)" not in prompt
    assert judge.version.startswith("S-")


def test_still_judge_compares_the_subject_with_the_approved_reference(tmp_path: Path) -> None:
    template = prompt_file("still_judge.md").read_text()
    ref = tmp_path / "subject.png"
    ref.write_bytes(b"subject-a")
    with_ref = StillJudge(template, [], reference=ref)
    prompt = with_ref.prompt("A person.", "-")
    assert "(attached image 2)" in prompt and "reference picture wins" in prompt
    assert StillJudge(template, []).version != with_ref.version  # no reference -> a different judge
    ref.write_bytes(b"subject-b")
    assert StillJudge(template, [], reference=ref).version != with_ref.version  # new reference -> re-judge


def test_another_model_is_another_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    template = prompt_file("still_judge.md").read_text()
    monkeypatch.setenv("LLM_MODEL", "model-a")
    a = StillJudge(template, []).version
    monkeypatch.setenv("LLM_MODEL", "model-b")
    assert StillJudge(template, []).version != a


def test_still_judge_asks_for_a_compact_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict[str, Any] = {}

    def fake_ask_json(prompt: str, images: list[Path], **kw: Any) -> dict[str, Any]:
        sent.update(kw, prompt=prompt)
        return {"issues": [{"category": "period_wrong", "severity": 3, "what": "modern helmet"}], "truncated": True}

    monkeypatch.setattr(judges, "ask_json", fake_ask_json)
    still = tmp_path / "still.png"
    still.write_bytes(b"png")
    v = StillJudge(prompt_file("still_judge.md").read_text(), []).judge(still, "A soldier.", "-")
    issues = sent["schema"]["properties"]["issues"]
    assert issues["maxItems"] == len(STILL_CATEGORIES) - 1
    assert issues["items"]["properties"]["what"]["maxLength"] == SHORT_WHAT
    assert sent["answer_tokens"] == judges.STILL_ANSWER_TOKENS < MAX_ANSWER
    assert "at most one issue per category" in sent["prompt"] and "under 15 words" in sent["prompt"]
    assert not v.passed and v.categories == ["period_wrong"]


def test_a_still_is_compared_with_the_owners_subject_shots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[list[Path]] = []
    answers = iter([{"same": True, "differs": ""}, {"same": False, "differs": "white legs, other coat pattern"}])
    monkeypatch.setattr(judges, "ask_json", lambda prompt, images, **kw: sent.append(images) or next(answers))
    still, one, two = tmp_path / "s.png", tmp_path / "1.png", tmp_path / "2.png"
    assert judges.ask_same(still, [one, two]) == ""
    assert judges.ask_same(still, [one, two]) == "white legs, other coat pattern"
    assert sent[0] == [still, one, two]


def test_each_never_show_rule_is_one_question(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    answer = {"r0": False, "r1": True}
    monkeypatch.setattr(judges, "ask_json", lambda prompt, images, **kw: sent.append(prompt) or answer)
    assert judges.ask_shows(Path("s.png"), ["modern helmets", "shoulder patches."]) == ["shoulder patches."]
    assert "r1: Does the picture show shoulder patches?" in sent[0]
    assert judges.ask_shows(Path("s.png"), []) == [] and len(sent) == 1
