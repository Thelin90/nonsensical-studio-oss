"""The thinker: before any GPU time, the open vision model plans each shot's motion from the approved still
(attached), the narration line and everything we have learned (prompt rules + CLAUDE.md animation lessons)."""

import re
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.llm import ask_json
from nonsensical_studio.domain.animation.prompt_rules import RULES
from nonsensical_studio.domain.llm.plan_schema import MAX_TEXT, object_schema, plan_schema

CJK = re.compile(r"[\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]+")  # the 8B slips into Chinese mid-sentence


def lessons(claude_md: Path) -> str:
    """The 'Animation' section of CLAUDE.md: the lessons in prose."""
    text = claude_md.read_text() if claude_md.exists() else ""
    start = text.find("## Animation")
    end = text.find("\n## ", start + 1)
    return text[start:end] if start >= 0 else ""


class Thinker:
    def __init__(self, claude_md: Path, notes: str = "", rules: list[str] | None = None) -> None:
        self.claude_md = claude_md
        self.notes = notes  # project rules (judge.txt)
        self.rules = rules or []  # role "thinker" lessons from knowledge/lessons.yaml (domain.llm.context.role_rules)

    def plan(self, still: Path, line: str, current: str, complaint: str = "") -> dict[str, Any]:
        rules = "\n".join(f"- avoid /{r.pattern}/ ({r.category}): {r.why}" for r in RULES)
        prompt = f"""You plan one shot of an AI-animated YouTube Short. Wan 2.2 image-to-video will animate this
approved still (attached image 1).
Narration over this shot: "{line}"
Current motion prompt: "{current}"
Problem with the last take (from the owner's review, may be empty): "{complaint}"
Project rules: {self.notes or "-"}
Prompt rules learned from bad takes:
{rules}
Animation lessons:
{lessons(self.claude_md)}
Lessons from owner reviews (knowledge/lessons.yaml):
{chr(10).join(f"- {r}" for r in self.rules) or "-"}
Write a motion prompt (one sentence, under 60 words) that makes the narration visible, keeps the subject
intact, and gives at least one person or thing a clear small motion. Wan follows the image far more than
the text: if the action needs something positioned differently (a tool at its target), say so in still_edit
as a short image-edit instruction, else null. Write 1-3 yes/no checks a judge can verify from 6 frames,
phrased so the correct answer is yes. If the action is small and precise (a drop from a dropper, a blink, a flicker),
the motion metrics will call it frozen: then set gate to {{"min_motion": 0.02, "min_peak_motion": 0.15,
"max_head": 0.5}} so the judge decides instead; otherwise gate is null.
Answer with only JSON: {{"prompt": str, "checks": [str], "risks": [str], "still_edit": str | null,
"gate": object | null}}"""
        plan: dict[str, Any] = ask_json(prompt, [still], kind="thinker", schema=plan_schema())
        return plan

    def polish(self, still: Path, scene: str, findings: list[str]) -> str:
        """The findings as one positive edit target: the Qwen-Image-Edit guide rewrites edit prompts with a vision
        model, and a list of faults in the prompt drew them again. Labelled sections, as H3 lays out a prompt."""
        prompt = f"""task: turn a picture judge's findings into an image-edit target that says what the picture shows.
inputs:
- Picture 1: the current still (attached).
- scene: "{scene}"
- findings: {"; ".join(findings)}
rules:
- Describe each fix as the look it must have, in concrete visual words: shape, material, colour, light.
- Name only things that belong in the picture, as the scene describes them.
- One or two sentences, under 40 words, in English.
output: JSON {{"fix": str}}"""
        answer = ask_json(
            prompt, [still], kind="polish", schema=object_schema({"fix": {"type": "string", "maxLength": MAX_TEXT}})
        )
        return CJK.sub("", str(answer.get("fix", ""))).strip()

    def step(self, still: Path, state: Any, tools: dict[str, str], traits: str = "") -> dict[str, Any]:
        """The agent's next action for one shot: one of the allowed tools, with an instruction (an edit to make, or
        what the new motion prompt must fix) and a reason. The still is attached so it decides from the picture."""
        from nonsensical_studio.domain.agent.policy import step_schema

        listed = "\n".join(f"- {name}: {what}" for name, what in tools.items())
        prompt = f"""You run one shot of an AI-animated YouTube Short until it is right, using tools. The shot's
current still is attached (image 1).
Narration over this shot: "{state.line}"
Subject: {traits or "-"}
Must not change (the owner liked these): {"; ".join(state.keep) or "-"}
Project rules: {self.notes or "-"}
Lessons from owner reviews of earlier Shorts, often about other subjects. Follow them as rules, but never add their
animals, objects or wording to this shot:
{chr(10).join(f"- {r}" for r in self.rules) or "-"}
What you did so far (newest last):
{chr(10).join(state.history) or "- nothing yet"}
Tools you may call now:
{listed}
Pick the one tool that best fixes the most serious open problem:
- The still itself is wrong (the subject looks different from the description, a wrong object, wrong era): edit_still.
  An edit changes ONE picture: it cannot add motion, wind, a turn of the head or anything that happens over time.
- A take failed on how it moves (barely moves, too chaotic, changed shape, a missing part appeared,
  turned into another look): plan_motion, with what the new prompt must fix. Motion problems come from the prompt.
- The still passed and there is a plan but no passing take yet: animate.
- The same action failed the same way twice: do something different, never the same again.
For edit_still, the instruction is a short image-edit sentence that names only what to change and says to keep
everything else. To fix the subject, name the traits from "Subject" it must have. Never add a figure, animal or object
that the narration does not name. For plan_motion, it is what the new prompt must fix.
Answer with only JSON: {{"tool": str, "instruction": str, "why": str}}"""
        answer: dict[str, Any] = ask_json(prompt, [still], kind="agent", schema=step_schema(list(tools)))
        return answer | {"instruction": CJK.sub("", answer.get("instruction", "")).strip()}  # the editor reads English
