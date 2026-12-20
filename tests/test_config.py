from pathlib import Path

import pytest

from nonsensical_studio import config


def test_engine_ships_the_files_it_needs() -> None:
    assert {"era.md", "judge.md", "still_judge.md"} <= {p.name for p in config.prompt_files()}
    assert config.query_files()
    assert config.CAPTION_FONT.exists() and config.TITLE_FONT.exists()
    assert (config.PACKAGE / "studio.just").exists()


def test_a_workspace_prompt_replaces_the_shipped_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "prompts").mkdir()
    mine = tmp_path / "prompts" / "judge.md"
    mine.write_text("my own judge")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert config.prompt_file("judge.md") == mine
    assert config.prompt_file("era.md").parent == config.PACKAGE / "prompts"


def test_workspace_queries_are_added_to_the_shipped_ones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shipped = len(config.query_files())
    (tmp_path / "knowledge" / "queries").mkdir(parents=True)
    (tmp_path / "knowledge" / "queries" / "99-mine.sql").write_text("-- Mine\nselect 1")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert len(config.query_files()) == shipped + 1
