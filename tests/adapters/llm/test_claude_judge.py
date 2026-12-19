from pathlib import Path

from adapters.llm.claude_judge import ClaudeJudge
from config import ROOT
from domain.llm.context import judge_rules


def test_judge_gets_every_active_judge_lesson_and_versions_by_them(tmp_path: Path) -> None:
    lessons = [
        {"id": "a", "rule": "r", "severity_rule": "Extra leg is severity 3.", "roles": ["judge"]},
        {"id": "b", "rule": "r", "severity_rule": "Old rule.", "roles": ["judge"], "status": "retired"},
        {"id": "c", "rule": "thinker only", "roles": ["thinker"]},
    ]
    assert judge_rules(lessons) == ["Extra leg is severity 3."]
    template = (ROOT / "prompts" / "judge.md").read_text()
    one = ClaudeJudge(tmp_path, "", template, judge_rules(lessons))
    assert "Extra leg is severity 3." in one.prompt(tmp_path / "s.png", tmp_path / "e.png", ["check"])
    lessons.append({"id": "d", "rule": "r", "severity_rule": "Fused figure is severity 3.", "roles": ["judge"]})
    assert ClaudeJudge(tmp_path, "", template, judge_rules(lessons)).version != one.version
