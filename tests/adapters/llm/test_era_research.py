from typing import Any

from nonsensical_studio.adapters.llm.era import Era
from nonsensical_studio.adapters.research.wikipedia_sources import Source, most_mentioned, wikidata_dates
from nonsensical_studio.config import prompt_file
from nonsensical_studio.domain.script.era import problems
from nonsensical_studio.domain.script.era_schema import era_schema, lines_schema

URL = "https://en.wikipedia.org/wiki/Sergeant_Stubby"


def test_era_prompt_lists_every_source_with_its_url() -> None:
    src = [Source(URL, "Sergeant Stubby", "Stubby was a dog."), Source("https://w/Q1", "x (Wikidata)", "born 1916")]
    prompt = Era(prompt_file("era.md")).prompt("Sergeant Stubby", src, ["In 1917, a dog."])
    assert "1. In 1917, a dog." in prompt and f"SOURCE {URL}" in prompt and "born 1916" in prompt
    assert '"events"' in prompt and "WebSearch" not in prompt


def test_schema_allows_only_fetched_urls_and_one_entry_per_line() -> None:
    s = era_schema([URL], 3)
    assert s["properties"]["events"]["items"]["properties"]["sources"]["items"]["enum"] == [URL]
    assert s["properties"]["lines"]["required"] == ["1", "2", "3"]
    assert lines_schema(["e1"], 2)["properties"]["2"]["items"]["enum"] == ["e1"]


def test_a_source_that_was_not_read_is_a_problem() -> None:
    event: dict[str, Any] = {"id": "e1", "certainty": "documented", "sources": ["https://made.up/page"]}
    assert any("not read" in p for p in problems({"events": [event], "read": [URL]}))
    assert not any("not read" in p for p in problems({"events": [event | {"sources": [URL]}], "read": [URL]}))


def test_linked_articles_are_picked_by_mentions_and_dates_by_precision() -> None:
    text = "Stubby served with the 102nd Infantry Regiment. Conroy took him to France. The 102nd Infantry Regiment."
    links = ["France", "102nd Infantry Regiment", "List of dogs", "Conroy", "Germany"]
    assert most_mentioned(text, links, 2) == ["102nd Infantry Regiment", "Conroy"]
    claim = {"mainsnak": {"datavalue": {"value": {"time": "+1926-03-16T00:00:00Z", "precision": 11}}}}
    year = {"mainsnak": {"datavalue": {"value": {"time": "+1916-00-00T00:00:00Z", "precision": 9}}}}
    decade = {"mainsnak": {"datavalue": {"value": {"time": "+1910-00-00T00:00:00Z", "precision": 8}}}}
    assert wikidata_dates({"P570": [claim], "P569": [year]}) == ["born 1916", "died 1926-03-16"]
    assert wikidata_dates({"P569": [decade], "P571": [claim]}) == ["born 1910s"]
