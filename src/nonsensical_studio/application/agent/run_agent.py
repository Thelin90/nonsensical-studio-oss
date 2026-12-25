"""The agent loop: per shot, the thinker picks the next tool, the code runs it and checks the rules, until the shot
is done or the budget is spent. Tools are injected, so this never imports an adapter."""

from collections.abc import Callable
from typing import Any

from nonsensical_studio.domain.agent.policy import TOOLS, ShotState, allowed, over, record

# A tool takes the shot state and the thinker's instruction and returns what happened, in one line. It updates the
# state's flags itself (still_ok, planned, clip_ok), so the rules see the truth, not the model's claim.
Tool = Callable[[ShotState, str], str]
Decide = Callable[[ShotState, dict[str, str]], dict[str, Any]]  # state, allowed tools -> {tool, instruction, why}


def run_shot(state: ShotState, decide: Decide, tools: dict[str, Tool], log: Callable[[dict[str, Any]], None]) -> str:
    """Run one shot to "finished" or "gave up: ...". A tool the rules do not allow now is refused and remembered."""
    while not over(state):
        options = {t: TOOLS[t] for t in allowed(state)}
        choice = decide(state, options)
        tool, instruction = choice.get("tool", ""), choice.get("instruction", "")
        if tool not in options:
            result = f"refused: {tool!r} is not allowed now (allowed: {', '.join(options)})"
        elif tool == "finish":
            state.done, result = "finished", "finished"
        elif tool == "give_up":
            state.done = result = f"gave up: {instruction}"
        else:
            try:
                result = tools[tool](state, instruction)
            except Exception as e:  # a failed tool is one failed step, so the other shots still run
                result = f"error: {type(e).__name__}: {str(e)[-200:]}"
        record(state, tool, instruction, result)
        log({"shot": state.shot, "tool": tool, "instruction": instruction, "why": choice.get("why", ""),
             "result": result})  # fmt: skip
    if not state.done:
        state.done = "gave up: step budget spent"
    return state.done
