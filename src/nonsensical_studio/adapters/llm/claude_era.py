"""The era dossier through headless Claude Code with web search (free; no vidIQ)."""

from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.claude_cli import ask_claude_json
from nonsensical_studio.domain.script import era


class ClaudeEra:
    def __init__(self, template: Path) -> None:
        self.template = template.read_text()

    def prompt(self, topic: str, wikipedia: str, narration: list[str]) -> str:
        numbered = "\n".join(f"{n}. {line}" for n, line in enumerate(narration, start=1)) or "-"
        shape = (era.__doc__ or "").split("Shape (keys the pipeline reads; Claude may add more):")[-1].strip()
        return self.template.format(topic=topic, wikipedia=wikipedia or "-", narration=numbered, shape=shape)

    def research(self, topic: str, wikipedia: str, narration: list[str]) -> dict[str, Any]:
        answer = ask_claude_json(
            self.prompt(topic, wikipedia, narration), "WebSearch,WebFetch", timeout=3600, kind="era"
        )
        if not isinstance(answer, dict):
            raise ValueError("era research did not return a JSON object")
        return answer


def link_lines(dossier: dict[str, Any], narration: list[str]) -> dict[str, list[str]]:
    """Tie each narration line to the dossier's event ids (no web search): for a rewritten script."""
    events = [{k: e.get(k) for k in ("id", "date", "fact", "certainty")} for e in dossier.get("events") or []]
    numbered = "\n".join(f"{n}. {line}" for n, line in enumerate(narration, start=1))
    prompt = f"""Events of a history story (sourced):
{events}
Narration lines of a Short about it:
{numbered}
For every line, list the event ids whose facts back what the line says (empty list if no event backs it, e.g. a
pure joke line backed by the line before it: then give that line's events). Answer with only JSON:
{{"<line number>": ["e1", ...], ...}}"""
    answer = ask_claude_json(prompt, timeout=600, kind="era_lines")
    return {str(k): list(v) for k, v in answer.items()}
