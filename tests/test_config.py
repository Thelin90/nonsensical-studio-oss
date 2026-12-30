from pathlib import Path

import pytest

from nonsensical_studio import config


def test_engine_ships_the_files_it_needs() -> None:
    assert {"era.md", "judge.md", "still_judge.md"} <= {p.name for p in config.prompt_files()}
    assert "engine" in config.query_seeds()
    assert config.CAPTION_FONT.exists() and config.TITLE_FONT.exists()
    assert (config.PACKAGE / "studio.just").exists()


def test_a_workspace_prompt_replaces_the_shipped_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "prompts").mkdir()
    mine = tmp_path / "prompts" / "judge.md"
    mine.write_text("my own judge")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert config.prompt_file("judge.md") == mine
    assert config.prompt_file("era.md").parent == config.PACKAGE / "prompts"


def test_a_workspace_query_file_is_seeded_after_the_engine_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "knowledge").mkdir()
    (tmp_path / "knowledge" / "queries.sql").write_text("-- name: mine\n-- Mine\nselect 1")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert list(config.query_seeds()) == ["engine", "workspace"]
