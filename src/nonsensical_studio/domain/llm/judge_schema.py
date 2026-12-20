"""The JSON shape every judge answers in, as a JSON Schema: lets a server force valid output (structured outputs)."""

from typing import Any


def issues_schema(categories: list[str]) -> dict[str, Any]:
    """{"issues": [{"category": one of categories, "severity": 1|2|3, "what": text}]}; an empty list passes."""
    issue = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(categories)},
            "severity": {"type": "integer", "enum": [1, 2, 3]},
            "what": {"type": "string"},
        },
        "required": ["category", "severity", "what"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"issues": {"type": "array", "items": issue}},
        "required": ["issues"],
        "additionalProperties": False,
    }
