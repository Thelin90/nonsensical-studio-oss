"""The agent's eval: known shot situations and the tools a good next step would pick (knowledge/agent_cases.yaml).
Before a release the score must not fall: does the thinker pick a right tool where it matters?"""

from collections.abc import Callable
from typing import Any

from nonsensical_studio.domain.agent.policy import TOOLS, ShotState, allowed

Decide = Callable[[ShotState, dict[str, str], dict[str, Any]], dict[str, Any]]  # state, tools, case -> choice


def state_of(case: dict[str, Any]) -> ShotState:
    """A case's situation as the agent sees it: flags, keep-list and the history so far."""
    fields = ("still_ok", "planned", "clip_ok", "motion_seed")
    s = ShotState(int(case.get("shot", 1)), case.get("line", ""), list(case.get("keep", [])))
    for name in fields:
        if name in case:
            setattr(s, name, case[name])
    s.history = list(case.get("history", []))
    for line in s.history:  # "2. animate() -> ..." spent one animate call
        tool = line.split(" ", 1)[-1].split("(", 1)[0]
        s.spent[tool] = s.spent.get(tool, 0) + 1
    return s


def eval_agent(cases: list[dict[str, Any]], decide: Decide) -> tuple[list[dict[str, Any]], float]:
    """Each case -> the tool picked and whether it is one of the expected ones; and the share right."""
    rows = []
    for case in cases:
        state = state_of(case)
        options = {t: TOOLS[t] for t in allowed(state)}
        choice = decide(state, options, case)
        said = str(choice.get("instruction", "")).lower()
        # "forbid": words the instruction must not contain, e.g. another project's subject borrowed from a lesson
        ok = choice.get("tool") in case["expect"] and not any(w.lower() in said for w in case.get("forbid", []))
        rows.append({"id": case["id"], "picked": choice.get("tool"), "expect": case["expect"], "ok": ok,
                     "instruction": choice.get("instruction", "")})  # fmt: skip
    return rows, (sum(r["ok"] for r in rows) / len(rows) if rows else 0.0)
