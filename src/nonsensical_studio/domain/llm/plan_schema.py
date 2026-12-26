"""The thinker's answer as a JSON Schema, so the server forces a plan that `just think` can always parse."""

from typing import Any

# Caps keep a small model's answer short enough to finish (see judge_schema.py).
MAX_TEXT = 400  # characters
MAX_LIST = 4


def object_schema(props: dict[str, Any]) -> dict[str, Any]:
    """A closed JSON Schema object: every property required."""
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


def plan_schema() -> dict[str, Any]:
    """{"prompt", "checks": [str], "risks": [str], "still_edit": str|null, "gate": {min_motion,...}|null}."""
    text = {"type": "string", "maxLength": MAX_TEXT}
    texts = {"type": "array", "items": text, "maxItems": MAX_LIST}
    gate = object_schema({k: {"type": "number"} for k in ("min_motion", "min_peak_motion", "max_head")})
    return object_schema(
        {"prompt": text, "checks": texts, "risks": texts, "still_edit": _nullable(text), "gate": _nullable(gate)}
    )
