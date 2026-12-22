"""The JSON shape every judge answers in, as a JSON Schema: lets a server force valid output (structured outputs)."""

from typing import Any

# A small model can run on inside one "what" until it hits its token limit, which leaves cut-off JSON (Qwen3-VL-8B,
# still 02, 2026-12-22). Caps keep every answer short enough to finish; real judge answers need a sentence or two.
MAX_ISSUES = 8
MAX_WHAT = 300  # characters


def issues_schema(categories: list[str]) -> dict[str, Any]:
    """{"issues": [{"category": one of categories, "severity": 1|2|3, "what": text}]}; an empty list passes."""
    issue = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(categories)},
            "severity": {"type": "integer", "enum": [1, 2, 3]},
            "what": {"type": "string", "maxLength": MAX_WHAT},
        },
        "required": ["category", "severity", "what"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"issues": {"type": "array", "items": issue, "maxItems": MAX_ISSUES}},
        "required": ["issues"],
        "additionalProperties": False,
    }
