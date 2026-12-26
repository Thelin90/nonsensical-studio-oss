"""The agent loop: the thinker picks the next tool, the code runs it and checks the rules, until the shot or topic is
done or the budget is spent. Tools are injected, so this never imports an adapter."""

from collections.abc import Callable
from typing import Any

from nonsensical_studio.domain.agent.policy import (
    SCRIPT_TOOLS,
    TOOLS,
    ScriptState,
    allowed,
    over,
    record,
    script_allowed,
)
from nonsensical_studio.domain.machine.states import Failed

# A tool takes the state and the thinker's instruction and returns what happened, in one line. It updates the
# state's flags itself (still_ok, planned, clip_ok; written, lint), so the rules see the truth, not the model's claim.
Tool = Callable[[Any, str], str]
Decide = Callable[[Any, dict[str, str]], dict[str, Any]]  # state, allowed tools -> {tool, instruction, why}


def run_agent(state: Any, decide: Decide, tools: dict[str, Tool], log: Callable[[dict[str, Any]], None],
              rules: Callable[[Any], list[str]] = allowed, described: dict[str, str] = TOOLS) -> str:  # fmt: skip
    """Run to "finished" or "gave up: ...". A tool the rules do not allow now is refused and remembered."""
    while not over(state) and (options := {t: described[t] for t in rules(state)}):
        choice = decide(state, options)
        tool, instruction = choice.get("tool", ""), choice.get("instruction", "")
        if tool not in options:
            result = f"refused: {tool!r} is not allowed now (allowed: {', '.join(options)})"
        elif tool == "finish":
            state.done, result = "finished", "finished"
        elif tool == "give_up":
            state.done = result = f"gave up: {instruction or (state.history[-1] if state.history else 'no reason')}"
        else:
            try:
                result = tools[tool](state, instruction)
            except Exception as e:  # a failed tool is one failed step, so the other shots still run
                result = f"error: {type(e).__name__}: {str(e)[-200:]}"
        record(state, tool, instruction, result)
        log({"tool": tool, "instruction": instruction, "why": choice.get("why", ""), "result": result})
    if not state.done:
        state.done = "gave up: step budget spent" + (f"; last: {state.history[-1]}" if state.history else "")
    return str(state.done)


def run_script(state: ScriptState, decide: Decide, tools: dict[str, Tool], log: Callable[[dict[str, Any]], None]
               ) -> str:  # fmt: skip
    """The machine's `script` step. Spent rewrites fail the topic at once, with the lint errors as the result."""
    if (outcome := run_agent(state, decide, tools, log, script_allowed, SCRIPT_TOOLS)) != "finished":
        raise Failed(f"{outcome}; lint: {'; '.join(state.lint)}" if state.lint else outcome)
    return f"script, subject and upload pack written after {len(state.history)} steps"
