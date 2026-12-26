"""The JSON shape every judge answers in, as a JSON Schema: lets a server force valid output (structured outputs)."""

import json
import re
from typing import Any

# A small model can run on inside one "what" until it hits its token limit, which leaves cut-off JSON (Qwen3-VL-8B,
# still 02, 2026-12-22). Caps keep every answer short enough to finish; real judge answers need a sentence or two.
MAX_ISSUES = 8
MAX_WHAT = 300  # characters
SHORT_WHAT = 80  # characters: the compact answer, one short reason per issue


def issues_schema(categories: list[str], max_issues: int = MAX_ISSUES, max_what: int = MAX_WHAT) -> dict[str, Any]:
    """{"issues": [{"category": one of categories, "severity": 1|2|3, "what": text}]}; an empty list passes."""
    issue = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(categories)},
            "severity": {"type": "integer", "enum": [1, 2, 3]},
            "what": {"type": "string", "maxLength": max_what},
        },
        "required": ["category", "severity", "what"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"issues": {"type": "array", "items": issue, "maxItems": max_issues}},
        "required": ["issues"],
        "additionalProperties": False,
    }


_ISSUE = re.compile(r'\{[^{}]*"category"[^{}]*\}', re.DOTALL)


def salvage_issues(text: str) -> dict[str, Any]:
    """Every complete issue object in an answer cut off before its closing brackets; a half-written one is dropped."""
    issues = []
    for match in _ISSUE.finditer(text):
        try:
            issues.append(json.loads(match.group(0)))
        except json.JSONDecodeError:
            continue
    return {"issues": issues, "truncated": True}
