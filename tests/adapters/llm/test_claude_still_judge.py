from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.claude_still_judge import ClaudeStillJudge
from nonsensical_studio.config import prompt_file
from nonsensical_studio.domain.llm.context import judge_rules


def test_still_judge_prompt_is_built_from_still_judge_lessons(lessons: list[dict[str, Any]]) -> None:
    rules = judge_rules(lessons, "still-judge")
    judge = ClaudeStillJudge(prompt_file("still_judge.md").read_text(), rules)
    prompt = judge.prompt(Path("shots/06.png"), 'He said "hi"', "Never show:\n- red armbands")
    assert len(rules) >= 5 and "red insignia" in prompt and "- red armbands" in prompt and "shots/06.png" in prompt
    assert judge.version.startswith("S-")


def test_still_judge_compares_the_subject_with_the_approved_reference(tmp_path: Path) -> None:
    template = prompt_file("still_judge.md").read_text()
    ref = tmp_path / "subject.png"
    ref.write_bytes(b"dog-a")
    with_ref = ClaudeStillJudge(template, [], reference=ref)
    prompt = with_ref.prompt(Path("shots/07.png"), "A spy.", "-")
    assert str(ref) in prompt and "reference picture wins" in prompt
    assert ClaudeStillJudge(template, []).version != with_ref.version  # no reference -> a different judge
    ref.write_bytes(b"dog-b")
    assert ClaudeStillJudge(template, [], reference=ref).version != with_ref.version  # new reference -> re-judge
