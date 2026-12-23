"""The era dossier from the open model, written only from Wikipedia and Wikidata pages the code fetched
(adapters/research/wikipedia_sources.py): every source it cites is a page it read."""

from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.llm import ask_json
from nonsensical_studio.adapters.research.wikipedia_sources import Source
from nonsensical_studio.domain.script import era
from nonsensical_studio.domain.script.era_schema import era_schema, lines_schema

ANSWER_TOKENS = 6000  # a dossier is far longer than a verdict; the sources plus this fit the 16k context


def _numbered(narration: list[str]) -> str:
    return "\n".join(f"{n}. {line}" for n, line in enumerate(narration, start=1)) or "-"


class Era:
    def __init__(self, template: Path) -> None:
        self.template = template.read_text()

    def prompt(self, topic: str, sources: list[Source], narration: list[str]) -> str:
        shape = (era.__doc__ or "").split("Shape (keys the pipeline reads):")[-1].strip()
        read = "\n\n".join(f"SOURCE {s.url}\n{s.title}\n{s.text}" for s in sources)
        return self.template.format(topic=topic, sources=read, narration=_numbered(narration), shape=shape)

    def research(self, topic: str, sources: list[Source], narration: list[str]) -> dict[str, Any]:
        urls = [s.url for s in sources]
        schema = era_schema(urls, len(narration))
        dossier: dict[str, Any] = ask_json(
            self.prompt(topic, sources, narration), kind="era", schema=schema, timeout=1800,
            answer_tokens=ANSWER_TOKENS,
        )  # fmt: skip
        return dossier | {"read": urls}


def link_lines(dossier: dict[str, Any], narration: list[str]) -> dict[str, list[str]]:
    """Tie each narration line to the dossier's event ids: for a rewritten script."""
    events = [{k: e.get(k) for k in ("id", "date", "fact", "certainty")} for e in dossier.get("events") or []]
    prompt = f"""Events of a history story (sourced):
{events}
Narration lines of a Short about it:
{_numbered(narration)}
For every line, list the event ids whose facts back what the line says (empty list if no event backs it, e.g. a
pure joke line backed by the line before it: then give that line's events). Answer with only JSON:
{{"<line number>": ["e1", ...], ...}}"""
    schema = lines_schema([str(e["id"]) for e in events if e.get("id")], len(narration))
    answer = ask_json(prompt, kind="era_lines", schema=schema)
    return {str(k): list(v) for k, v in answer.items()}
