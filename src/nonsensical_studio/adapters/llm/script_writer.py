"""The research agent's open model: it picks the next tool and writes the script, the subject traits and the upload
pack, each only from the era dossier. JSON Schemas force the shape; a line may cite only the dossier's event ids."""

import json
from typing import Any

from nonsensical_studio.adapters.llm.llm import ask_json
from nonsensical_studio.domain.agent.policy import step_schema
from nonsensical_studio.domain.llm.plan_schema import object_schema

TEXT = {"type": "string", "maxLength": 400}


def _texts(most: int, least: int = 0, text: dict[str, Any] = TEXT) -> dict[str, Any]:
    return {"type": "array", "items": text, "minItems": least, "maxItems": most}


def _facts(dossier: dict[str, Any]) -> str:
    keep = {"events": ("id", "date", "fact", "certainty"), "characters": ("name", "kind", "role", "look"),
            "myths": ("claim", "verdict", "say")}  # fmt: skip
    return json.dumps({k: [{f: x.get(f) for f in fs} for x in dossier.get(k) or []] for k, fs in keep.items()})


def _rules(rules: list[str]) -> str:
    return "\n".join(f"- {r}" for r in rules) or "-"


class ScriptWriter:
    def __init__(self, script_rules: list[str], packaging_rules: list[str]) -> None:
        self.script_rules = script_rules  # role "script" lessons (knowledge/lessons.yaml)
        self.packaging_rules = packaging_rules  # role "packaging" lessons

    def step(self, state: Any, tools: dict[str, str]) -> dict[str, Any]:
        listed = "\n".join(f"- {name}: {what}" for name, what in tools.items())
        prompt = f"""You turn one researched topic into a YouTube Short's script, using tools.
Topic: {state.topic}. {state.brief}
What you did so far (newest last):
{chr(10).join(state.history) or "- nothing yet"}
Tools you may call now:
{listed}
Pick the tool that moves the topic on. After a failed lint, write the script again and name every lint error to fix
in the instruction. Give up only when no tool can help.
Answer with only JSON: {{"tool": str, "instruction": str, "why": str}}"""
        answer: dict[str, Any] = ask_json(prompt, kind="research_agent", schema=step_schema(list(tools)))
        return answer

    def script(self, dossier: dict[str, Any], brief: str, instruction: str) -> dict[str, Any]:
        ids = [str(e["id"]) for e in dossier.get("events") or [] if e.get("id")]
        line = object_schema({"text": {"type": "string", "maxLength": 200},
                              "events": _texts(3, 1, {"type": "string", "enum": ids}), "prompt": TEXT})  # fmt: skip
        hook = _texts(2, 1, {"type": "string", "maxLength": 24})
        schema = object_schema({"hook": hook, "lines": _texts(14, 6, line)})
        prompt = f"""Write the script of a 35-40 second YouTube Short (about 110 words) from this era dossier only.
{brief}
Dossier: {_facts(dossier)}
Rules:
- Line 1 asks a question; a line by 6 seconds contradicts it.
- Each line is one picture: one or two short sentences, with the ids of the dossier events that back it.
- A line backed only by legend events carries a hedge: "the story goes", "they say", "legend says".
- prompt: the picture for the line, painted in its era: who, what they do, where, the period details.
- hook: the big title over the opening, 1-2 lines of at most 3 words, in capitals.
{_rules(self.script_rules)}
Fix now (may be empty): {instruction}
Answer with only JSON: {{"hook": [str], "lines": [{{"text": str, "events": [str], "prompt": str}}]}}"""
        answer: dict[str, Any] = ask_json(prompt, kind="script", schema=schema)
        return answer

    def subject(self, dossier: dict[str, Any]) -> dict[str, Any]:
        schema = object_schema({"subject": {"type": "string", "maxLength": 80}, "must": _texts(5, 1),
                                "never": _texts(4), "avoid_in_motion": _texts(4)})  # fmt: skip
        prompt = f"""The recurring subject of a Short, from this era dossier: {_facts(dossier)}
subject: the main character in a few words ("a small brindle dog"). must: the traits from its look that every
picture must show (body, head, coat, size). never: the wrong looks a painter would draw instead. avoid_in_motion:
body parts that change shape when they move.
Answer with only JSON: {{"subject": str, "must": [str], "never": [str], "avoid_in_motion": [str]}}"""
        answer: dict[str, Any] = ask_json(prompt, kind="subject", schema=schema)
        return answer

    def package(self, dossier: dict[str, Any], narration: list[str], instruction: str) -> dict[str, Any]:
        schema = object_schema({"title": {"type": "string", "maxLength": 60}, "options": _texts(4, 2),
                                "description": {"type": "string", "maxLength": 1500}})  # fmt: skip
        prompt = f"""Package this YouTube Short. Script:
{chr(10).join(narration)}
Dossier: {_facts(dossier)}
title: under 60 characters, teases the payoff, no hashtags, never states a legend as fact. options: other titles.
description: the story in 2-3 short paragraphs with the dossier's numbers, then a question for the comments.
{_rules(self.packaging_rules)}
Fix now (may be empty): {instruction}
Answer with only JSON: {{"title": str, "options": [str], "description": str}}"""
        answer: dict[str, Any] = ask_json(prompt, kind="package", schema=schema)
        return answer
