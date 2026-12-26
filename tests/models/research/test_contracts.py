import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked
from nonsensical_studio.models.research.contracts import SECTIONS, EraCharacter, EraEvent, Sourced

URL = ["https://en.wikipedia.org/wiki/Lighthouse"]


def test_era_sections() -> None:
    event = {"id": "e1", "date": "1890", "place": "a harbour", "people": ["the keeper"], "fact": "The lamp was lit.",
             "certainty": "documented", "sources": URL}  # fmt: skip
    assert checked([event], EraEvent, "era.json events")
    assert checked([{"name": "the keeper", "kind": "person", "look": "grey coat", "sources": URL}], EraCharacter, "x")
    assert checked([{"where": "the harbour", "show": ["fog"], "sources": URL}], Sourced, "era.json mood")
    assert set(SECTIONS) == {"events", "characters", "places", "dress", "mood", "world", "myths"}
    with pytest.raises(ContractError, match="era.json events row 2 field certainty"):
        checked([event, event | {"id": "e2", "certainty": "rumour"}], EraEvent, "era.json events")
    with pytest.raises(ContractError, match="field id"):
        checked([event, event], EraEvent, "era.json events")
