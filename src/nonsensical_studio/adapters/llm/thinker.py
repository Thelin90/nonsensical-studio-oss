"""The thinker: before any GPU time, the open vision model plans each shot's motion from the approved still
(attached), the narration line and everything we have learned (prompt rules + CLAUDE.md animation lessons)."""

import re
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.llm import ask_json
from nonsensical_studio.domain.animation.prompt_rules import RULES
from nonsensical_studio.domain.llm.plan_schema import MAX_TEXT, object_schema, plan_schema
from nonsensical_studio.domain.stills.subject import positive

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
        prompt = f"""task: plan one shot of an AI-animated YouTube Short. Wan 2.2 image-to-video animates
<Picture 1>, the approved still (attached).

inputs:
- line: "{line}" (the narration over this shot)
- current motion prompt: "{current}"
- problem with the last take (from the owner's review, may be empty): "{complaint}"
- project rules: {self.notes or "-"}
- prompt rules learned from bad takes:
{rules}
- animation lessons:
{lessons(self.claude_md)}
- lessons from owner reviews:
{chr(10).join(f"- {r}" for r in self.rules) or "-"}

prompt: one sentence under 60 words, written as motion + camera. The picture already sets the subject, scene and
look, so spend the words on what moves: give at least one person or thing a clear small motion that makes the line
visible, with its speed ("slowly"). End with one camera phrase: "fixed camera", "the camera pushes in slowly" or
"the camera pans left slowly". Keep it to one continuous action in one place, with the subject intact.
still_edit: Wan follows the picture far more than the text. When the action needs something placed differently
(a tool at its target), give a short image-edit instruction that says what the picture shows; otherwise null.
checks: 1-3 yes/no questions a judge can answer from 6 frames, phrased so the right answer is yes.
gate: for a small, precise action (a drop from a dropper, a blink, a flicker) the motion metrics read frozen: then
{{"min_motion": 0.02, "min_peak_motion": 0.15, "max_head": 0.5}}, so the judge decides; otherwise null.

output: only JSON: {{"prompt": str, "checks": [str], "risks": [str], "still_edit": str | null,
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
        prompt = f"""task: run one shot of an AI-animated YouTube Short until it is right, using tools.
<Picture 1> is the shot's current still (attached).

inputs:
- line: "{state.line}" (the narration over this shot)
- subject: {traits or "-"}
- kept by the owner, unchanged: {"; ".join(state.keep) or "-"}
- project rules: {self.notes or "-"}
- lessons from owner reviews of earlier Shorts, often about other subjects; follow them as rules and keep their
  animals, objects and wording out of this shot:
{chr(10).join(f"- {r}" for r in self.rules) or "-"}
- history (newest last):
{chr(10).join(state.history) or "- nothing yet"}
- tools you may call now:
{listed}

choose the one tool that fixes the most serious open problem:
- The still itself is wrong (the subject looks different from the description, a wrong object, wrong era): edit_still.
  An edit changes one picture: motion, wind, a turn of the head and anything over time belong to plan_motion.
- A take failed on how it moves (barely moves, too chaotic, changed shape, a missing part appeared, turned into
  another look): plan_motion, with what the new prompt must fix. Motion problems come from the prompt.
- The still passed and there is a plan with no passing take yet: animate.
- The same action failed the same way twice: choose a different one.

instruction:
- edit_still: one short image-edit sentence with a specific verb that says what the picture shows after the edit
  ("Change the explosion to a dark plume of earth and grey smoke"), and keeps everything else. To fix the subject,
  name the traits from "subject" it has. Add only figures, animals and objects the line names.
- plan_motion: what the new prompt must fix.

output: only JSON: {{"tool": str, "instruction": str, "why": str}}"""
        answer: dict[str, Any] = ask_json(prompt, [still], kind="agent", schema=step_schema(list(tools)))
        instruction = CJK.sub("", answer.get("instruction", "")).strip()  # the editor reads English
        return answer | {"instruction": positive(instruction) if answer.get("tool") == "edit_still" else instruction}
