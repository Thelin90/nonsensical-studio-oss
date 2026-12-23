"""The era dossier as a JSON Schema (the keys domain/script/era.py reads). Every `sources` entry must be one of the
URLs that were fetched, so the model cannot cite a page nobody read; lengths are capped so a small model finishes."""

from typing import Any

TEXT = 300  # characters per text field
ITEMS = {"events": 12, "characters": 6, "places": 4, "dress": 4, "mood": 3, "world": 5, "myths": 4}


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _list(item: dict[str, Any], most: int) -> dict[str, Any]:
    return {"type": "array", "items": item, "maxItems": most}


def era_schema(urls: list[str], lines: int) -> dict[str, Any]:
    text = {"type": "string", "maxLength": TEXT}
    texts = _list(text, 6)
    sources = {"type": "array", "items": {"type": "string", "enum": list(urls)}, "minItems": 1, "maxItems": 3}
    sections = {
        "events": _obj({"id": text, "date": text, "place": text, "people": texts, "fact": text,
                        "certainty": {"type": "string", "enum": ["documented", "reported", "legend"]},
                        "sources": sources}),
        "characters": _obj({"name": text, "kind": {"type": "string", "enum": ["person", "animal"]}, "role": text,
                            "look": text, "sources": sources}),
        "places": _obj({"name": text, "date": text, "show": texts, "never": texts, "sources": sources}),
        "dress": _obj({"who": text, "date": text, "show": texts, "never": texts, "sources": sources}),
        "mood": _obj({"where": text, "show": texts, "sources": sources}),
        "world": _obj({"date": text, "event": text, "sources": sources}),
        "myths": _obj({"claim": text, "verdict": {"type": "string", "enum": ["true", "reported", "legend", "false"]},
                       "say": text, "sources": sources}),
    }  # fmt: skip
    props: dict[str, Any] = {"topic": text, "period": text, "country": text}
    props |= {name: _list(item, ITEMS[name]) for name, item in sections.items()}
    props["never"] = _list(text, 10)
    props["lines"] = _obj({str(n): _list(text, 4) for n in range(1, lines + 1)})
    return _obj(props)


def lines_schema(event_ids: list[str], lines: int) -> dict[str, Any]:
    """{"1": [event id, ...], ...}: one entry per narration line, ids only from the dossier."""
    ids = {"type": "array", "items": {"type": "string", "enum": list(event_ids)}, "maxItems": 4}
    return _obj({str(n): ids for n in range(1, lines + 1)})
