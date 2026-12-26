"""Data contracts for era.json, the sourced era dossier (shape in domain/script/era.py), one model per section."""

import pandera.polars as pa

from nonsensical_studio.domain.project.contract import TEXTS, maybe
from nonsensical_studio.domain.script.era import CERTAINTY


class Sourced(pa.DataFrameModel):
    """Every dossier entry carries its sources (urls); places, dress, mood, world and myths add free text."""

    sources: maybe(TEXTS) = pa.Field(nullable=True)


class EraEvent(Sourced):
    """A dated event a narration line can point at."""

    id: str = pa.Field(unique=True)
    fact: str = pa.Field(str_length={"min_value": 1})
    date: str | None = pa.Field(nullable=True)
    place: str | None = pa.Field(nullable=True)
    people: maybe(TEXTS) = pa.Field(nullable=True)
    certainty: str | None = pa.Field(nullable=True, isin=list(CERTAINTY))


class EraCharacter(Sourced):
    """A person or animal in the story and how they look."""

    name: str = pa.Field(str_length={"min_value": 1})
    kind: str | None = pa.Field(nullable=True)
    role: str | None = pa.Field(nullable=True)
    look: str | None = pa.Field(nullable=True)


SECTIONS: dict[str, type[pa.DataFrameModel]] = {
    "events": EraEvent,
    "characters": EraCharacter,
    "places": Sourced,
    "dress": Sourced,
    "mood": Sourced,
    "world": Sourced,
    "myths": Sourced,
}
