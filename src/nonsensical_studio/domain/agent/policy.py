"""The agent's hard rules: which tools it may call now, its budget, and the compact memory it reads.

The thinker chooses; this code decides what it may choose from. The model can never animate a still that failed its
checks, spend past the budget, or call a tool that is not listed (owner, 2026-12-24: an agent loop so the human is
needed as little as possible, but with guardrails in code, not in the prompt).
"""

from dataclasses import dataclass, field
from typing import Any

TOOLS = {
    "check_still": "judge the still (narration, era, subject traits) and its likeness to the reference picture",
    "edit_still": "edit the still with an instruction (keeps the original; the reference picture is attached)",
    "plan_motion": "write a new motion prompt and judge checks for the still, addressing what went wrong",
    "animate": "make takes of the shot and run the metric gate (GPU, slow: use when the still and plan are ready)",
    "finish": "the shot is done: its picked take passed every check",
    "give_up": "stop and leave the shot to the owner, with the reason",
}
BUDGET = {"edit_still": 6, "animate": 3, "plan_motion": 4, "check_still": 8}
MAX_STEPS = 16


@dataclass
class ShotState:
    shot: int
    line: str
    keep: list[str] = field(default_factory=list)  # owner's keep-list: parts that must not change
    still_ok: bool | None = None  # None = not checked since the last edit
    planned: bool = False
    clip_ok: bool = False
    spent: dict[str, int] = field(default_factory=dict)
    history: list[str] = field(default_factory=list)  # one line per step: tool, instruction, result
    done: str = ""  # "finished" or "gave up: ..."
    motion_seed: int = 0  # the owner kept this take's motion: reuse its prompt and seed, never re-plan


def allowed(s: ShotState) -> list[str]:
    """The tools the thinker may call now, in the order of the loop: still first, then motion, then GPU time."""
    left = {t for t, n in BUDGET.items() if s.spent.get(t, 0) < n}
    if s.still_ok is None:
        tools = ["check_still"]
    elif not s.still_ok:
        tools = ["edit_still"]
    elif not s.planned:
        tools = ["plan_motion", "edit_still"]
    elif s.clip_ok:
        tools = ["finish", "plan_motion", "edit_still"]
    else:
        tools = ["animate", "plan_motion", "edit_still"]
    if s.motion_seed:  # a new prompt would lose the motion the owner kept
        tools = [t for t in tools if t != "plan_motion"]
    return [t for t in tools if t in left or t not in BUDGET] + ["give_up"]


def record(s: ShotState, tool: str, instruction: str, result: str) -> None:
    """Spend one call and remember it in one line (compact memory: retries must not crowd out the task)."""
    s.spent[tool] = s.spent.get(tool, 0) + 1
    s.history.append(f"{len(s.history) + 1}. {tool}({instruction[:160]}) -> {result[:300]}")


def over(s: ShotState) -> bool:
    return bool(s.done) or len(s.history) >= MAX_STEPS


def step_schema(tools: list[str]) -> dict[str, Any]:
    """The thinker's next action, forced by JSON Schema: one of the allowed tools, an instruction, a reason.
    Forced structured output instead of free tool calling: an 8B model keeps to an enum far better."""
    text = {"type": "string", "maxLength": 400}
    return {
        "type": "object",
        "properties": {"tool": {"type": "string", "enum": tools}, "instruction": text, "why": text},
        "required": ["tool", "instruction", "why"],
        "additionalProperties": False,
    }
