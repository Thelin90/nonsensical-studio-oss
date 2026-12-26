from typing import Any

from nonsensical_studio.adapters.llm.era import Era
from nonsensical_studio.adapters.research.wikipedia_sources import Source, most_mentioned, wikidata_dates
from nonsensical_studio.config import prompt_file
from nonsensical_studio.domain.script.era import problems
from nonsensical_studio.domain.script.era_schema import era_schema, lines_schema

URL = "https://en.wikipedia.org/wiki/The_Subject"


def test_era_prompt_lists_every_source_with_its_url() -> None:
    src = [Source(URL, "The Subject", "The subject was a cat."), Source("https://w/Q1", "x (Wikidata)", "born 1900")]
    prompt = Era(prompt_file("era.md")).prompt("The Subject", src, ["In 1913, a cat."])
    assert "1. In 1913, a cat." in prompt and f"SOURCE {URL}" in prompt and "born 1900" in prompt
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
    text = "The subject sailed with the River Company. The owner took it to the port. The River Company."
    links = ["port", "River Company", "List of cats", "owner", "town"]
    assert most_mentioned(text, links, 2) == ["River Company", "owner"]
    claim = {"mainsnak": {"datavalue": {"value": {"time": "+1928-03-16T00:00:00Z", "precision": 11}}}}
    year = {"mainsnak": {"datavalue": {"value": {"time": "+1900-00-00T00:00:00Z", "precision": 9}}}}
    decade = {"mainsnak": {"datavalue": {"value": {"time": "+1910-00-00T00:00:00Z", "precision": 8}}}}
    assert wikidata_dates({"P570": [claim], "P569": [year]}) == ["born 1900", "died 1928-03-16"]
    assert wikidata_dates({"P569": [decade], "P571": [claim]}) == ["born 1910s"]


def test_a_topic_slug_resolves_to_the_best_search_hit(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from nonsensical_studio.adapters.research import wikipedia_sources as w

    def get(api: str, params: dict) -> dict:  # type: ignore[type-arg]
        if params.get("list") == "search":
            return {"query": {"search": [{"title": "Some Cat"}]}}
        if params.get("titles") == "some-cat":
            return {"query": {"pages": [{"missing": True}]}}
        return {"query": {"pages": [{"title": params["titles"], "extract": "A cat.", "pageprops": {}}]}}

    monkeypatch.setattr(w, "_get", get)
    assert [s.title for s in w.fetch("some-cat")] == ["Some Cat"]
