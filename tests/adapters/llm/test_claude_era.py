from pathlib import Path

from adapters.llm.claude_era import ClaudeEra
from config import ROOT


def test_era_prompt_fills_the_template(tmp_path: Path) -> None:
    prompt = ClaudeEra(ROOT / "prompts" / "era.md").prompt("Sergeant Stubby", "Sergeant Stubby", ["In 1917, a dog."])
    assert "1. In 1917, a dog." in prompt and '"events"' in prompt and "{" in prompt
