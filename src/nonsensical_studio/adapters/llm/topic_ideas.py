"""Topic ideas from the open model, shaped by our playbook and by titles proven on the benchmark channels."""

from typing import Any

from nonsensical_studio.adapters.llm.llm import ask_json
from nonsensical_studio.config import CHANNEL_PROFILE
from nonsensical_studio.models.research.topic import Topic

TEXTS = ("name", "wikipedia_title", "angle", "hook_line", "title", "fit_reason")
FLAGS = ("fact_checkable", "is_myth", "myth_busting", "ad_friendly", "channel_fit")


def topics_schema(count: int) -> dict[str, Any]:
    """{"topics": [...]}: the Topic fields, so every idea parses."""
    props: dict[str, Any] = {k: {"type": "string", "maxLength": 200} for k in TEXTS}
    props |= {k: {"type": "boolean"} for k in FLAGS}
    item = {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    topics = {"type": "array", "items": item, "maxItems": count}
    return {"type": "object", "properties": {"topics": topics}, "required": ["topics"], "additionalProperties": False}


class TopicIdeas:
    def __init__(self, playbook: str = "", proven: str = "") -> None:
        self.playbook, self.proven = playbook, proven

    def propose(self, niche: str, count: int, avoid: list[str]) -> list[Topic]:
        prompt = f"""You research topics for this YouTube channel:
{CHANNEL_PROFILE}
What we have learned works (playbook):
{self.playbook or "-"}
Shorts that reached millions on channels we learn from (topic, title style; do not copy, find our own stories
in the same appeal - especially absurd ANIMAL history):
{self.proven or "-"}
Niche focus for this batch: {niche}.
Propose {count} true, well-documented stories that fit the channel exactly, with an absurd twist a viewer
grasps in 3 seconds. Prefer stories proven to go viral elsewhere, told from a fresher angle.
Do not propose: {avoid}.
Judge each honestly: channel_fit=false (with fit_reason) if it breaks any "does not fit" rule;
is_myth=true for popular stories historians reject.
wikipedia_title is the exact English Wikipedia article title; hook_line at most 9 words; title at most 50
characters, a curiosity gap, no clickbait lies.
Answer with only JSON: {{"topics": [{{"name", "wikipedia_title", "angle", "hook_line", "title",
"fact_checkable", "is_myth", "myth_busting", "ad_friendly", "channel_fit", "fit_reason"}}, ...]}}"""
        answer = ask_json(prompt, kind="topic_ideas", schema=topics_schema(count))
        fields = Topic.__dataclass_fields__
        return [Topic(**{k: v for k, v in item.items() if k in fields}) for item in answer["topics"]]
