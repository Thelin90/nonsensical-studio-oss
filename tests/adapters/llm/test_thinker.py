from pathlib import Path
from types import SimpleNamespace

import pytest

from nonsensical_studio.adapters.llm import thinker


def test_the_agent_step_drops_chinese_the_model_slipped_into(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answer = {"tool": "edit_still", "instruction": "Keep the士兵们 in the trench.", "why": "x"}
    monkeypatch.setattr(thinker, "ask_json", lambda *a, **k: answer)
    (tmp_path / "CLAUDE.md").write_text("")
    state = SimpleNamespace(line="a line", keep=[], history=[])
    step = thinker.Thinker(tmp_path / "CLAUDE.md").step(tmp_path / "s.png", state, {"edit_still": "edit"})
    assert step["instruction"] == "Keep the in the trench."


def test_polish_turns_findings_into_one_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(thinker, "ask_json", lambda prompt, *a, **k: seen.append(prompt) or {"fix": "A grey plume."})
    fix = thinker.Thinker(tmp_path / "CLAUDE.md").polish(tmp_path / "s.png", "a trench", ["comic sparks"])
    assert fix == "A grey plume." and "findings: comic sparks" in seen[0]


def test_an_edit_instruction_keeps_only_what_the_picture_shows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answer = {"tool": "edit_still", "instruction": "Change the explosion to grey smoke, no comic lines.", "why": "x"}
    monkeypatch.setattr(thinker, "ask_json", lambda *a, **k: answer)
    state = SimpleNamespace(line="a line", keep=[], history=[])
    step = thinker.Thinker(tmp_path / "CLAUDE.md").step(tmp_path / "s.png", state, {"edit_still": "edit"})
    assert step["instruction"] == "Change the explosion to grey smoke."
