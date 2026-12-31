"""The agent's hard rules: which tools it may call now, its budget, and the compact memory it reads.

The thinker chooses; this code decides what it may choose from. The model can never animate a still that failed its
checks, spend past the budget, or call a tool that is not listed (owner, 2026-12-24: an agent loop so the human is
needed as little as possible, but with guardrails in code, not in the prompt).
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

from nonsensical_studio.domain.llm.plan_schema import object_schema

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
        tools = ["plan_motion"]
    elif s.clip_ok:  # a clip that passes every check is done: re-planning it only risks a good take (eval-agent)
        tools = ["finish"]
    else:
        # a still the checks passed is not edited again until a take shows a problem (eval-agent, 2026-12-24: the
        # 8B kept re-editing passing stills instead of animating or re-planning)
        tools = ["animate", "plan_motion"] + (["edit_still"] if look_failed(s) else [])
        if s.history and " plan_motion(" in s.history[-1]:  # a fresh plan is tried before planning again (2026-12-24:
            tools = ["animate"]  # the 8B re-planned three times to fix a still detail no motion prompt can fix)
    if s.motion_seed:  # a new prompt would lose the motion the owner kept
        tools = [t for t in tools if t != "plan_motion"]
    return [t for t in tools if t in left or t not in BUDGET] + ["give_up"]


# Gate reasons about how the subject looks (domain/animation/clip_quality.problems): a still edit can help. Motion
# reasons (barely moves, too chaotic) come from the prompt, so only a new plan or another take can.
LOOK_FAILURES = ("another look", "changed shape", "missing part", "head appeared", "red shapes", "repainted", "drifted")


def look_failed(s: ShotState) -> bool:
    """Did the last take fail on the subject's look rather than on its motion?"""
    last = next((h for h in reversed(s.history) if " animate(" in h), "")
    return any(reason in last for reason in LOOK_FAILURES)


class Run(Protocol):  # a shot or a topic: what the loop spends and remembers
    spent: dict[str, int]
    history: list[str]
    done: str


def record(s: Run, tool: str, instruction: str, result: str) -> None:
    """Spend one call and remember it in one line (compact memory: retries must not crowd out the task)."""
    s.spent[tool] = s.spent.get(tool, 0) + 1
    s.history.append(f"{len(s.history) + 1}. {tool}({instruction[:160]}) -> {result[:300]}")


def over(s: Run) -> bool:
    return bool(s.done) or len(s.history) >= MAX_STEPS


def step_schema(tools: list[str]) -> dict[str, Any]:
    """The thinker's next action, forced by JSON Schema: one of the allowed tools, an instruction, a reason.
    Forced structured output instead of free tool calling: an 8B model keeps to an enum far better."""
    text = {"type": "string", "maxLength": 400}
    return object_schema({"tool": {"type": "string", "enum": tools}, "instruction": text, "why": text})


# The research agent's `script` step (docs/architecture.md, "The machine"): one topic from dossier to upload pack.
SCRIPT_TOOLS = {
    "build_dossier": "research the era from Wikipedia and Wikidata: sourced events, characters and their look",
    "write_script": "write narration.txt, hook.txt and prompts.txt: one sourced event per line, legends hedged",
    "lint_script": "check each line's sourced event, the legend hedges, the length and the opening",
    "write_subject": "write refs/subject.yaml and subject.txt, and gather a real subject's pictures into refs/real/",
    "package": "write upload.md: a title, title options and a description, from the packaging lessons",
    "finish": "the script passes the lint, and the subject and upload pack are written",
    "give_up": "stop and leave the topic to the owner, with the reason",
}
# build_dossier: a second try after a network error; write_script: the first draft and 3 rewrites
SCRIPT_BUDGET = {"build_dossier": 2, "write_script": 4, "lint_script": 4, "write_subject": 2, "package": 3}


@dataclass
class ScriptState:
    topic: str
    brief: str = ""  # the backlog's title idea, angle and hook
    dossier: bool = False
    written: bool = False
    lint: list[str] | None = None  # None = not linted since the last write
    subject: bool = False
    packaged: bool = False
    spent: dict[str, int] = field(default_factory=dict)
    history: list[str] = field(default_factory=list)
    done: str = ""


def script_allowed(s: ScriptState) -> list[str]:
    """In order: dossier, script, lint (a failed lint means a rewrite), subject, upload pack. [] = budget spent."""
    order = [("build_dossier", not s.dossier), ("write_script", not s.written or bool(s.lint)),
             ("lint_script", s.lint is None), ("write_subject", not s.subject),
             ("package", not s.packaged)]  # fmt: skip
    tool = next((t for t, needed in order if needed), "finish")
    stuck = bool(s.lint) or bool(s.history) and "error:" in s.history[-1]  # give_up only after a failed step
    return [tool, *["give_up"] * stuck] if s.spent.get(tool, 0) < SCRIPT_BUDGET.get(tool, 1) else []
