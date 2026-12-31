"""What a later learner needs from each agent step: the state it acted on, the fix it chose, and its rewards.

The still alone is not Markov: what works next depends on the rungs tried, the swaps spent and the budget left. So the
state is a summary built from the history (Sutton and Barto, 2nd ed., 17.3), and a fix is an option that runs until
the next still check (17.2).
"""

import re
from typing import Any

from nonsensical_studio.domain.agent.policy import BUDGET, ShotState

REWARD_VERSION = "r1"  # bump when step_reward or terminal changes, so old rewards are never mixed with new ones
GPU_COST = 0.01  # reward per GPU minute: a fix that passes in 10 minutes beats one that passes in 60
SEEDS = ("1", "2", "3")  # seeds per swap or redraw
GOOD = ("good", "same_subject")  # the owner's still labels that pass a still
_LIKENESS = re.compile(r"likeness (\d+\.\d+)")


def agent_state(s: ShotState, **context: Any) -> dict[str, Any]:
    """The shot's state before its next action, from the history; context adds what the runner knows (fault, swaps)."""
    tools = [h.split(". ", 1)[-1].split("(", 1)[0] for h in s.history]
    seen = [float(x) for h in s.history for x in _LIKENESS.findall(h)]
    trend = "" if len(seen) < 2 else "up" if seen[-1] > seen[-2] else "down" if seen[-1] < seen[-2] else "flat"
    return {"step": len(s.history), "tools_tried": sorted(set(tools)), "last_tool": tools[-1] if tools else "",
            "still_ok": s.still_ok, "planned": s.planned, "clip_ok": s.clip_ok,
            "likeness": seen[-1] if seen else None, "likeness_trend": trend,
            "budget_left": {t: n - s.spent.get(t, 0) for t, n in BUDGET.items()}} | context  # fmt: skip


def bucket(state: dict[str, Any]) -> str:
    """A small discrete context: what is wrong, and how many edits it has had (0, 1, 2 or more)."""
    edits = BUDGET["edit_still"] - state["budget_left"]["edit_still"]
    return f"{state.get('fault') or 'none'}:{min(edits, 2)}"


def ladder_fix(arms: list[str], rung: str, stuck: bool) -> str:
    """The hand ladder: a swap first, then the look rung, then a redraw once edits are stuck, else an edit."""
    return next(a for a in ("swap", rung, "redraw" if stuck else "", "edit") if a in arms)


def step_reward(tool: str, result: str, still_ok: bool | None, gpu_minutes: float | None) -> float:
    """A shaped reward: a finish is worth 1, giving up -1, a passing check 0.2, a refused or failed step -0.2."""
    base = 1.0 if tool == "finish" else -1.0 if result.startswith("gave up") else 0.0
    base += -0.2 if result.startswith(("refused", "error")) else 0.2 if tool == "check_still" and still_ok else 0.0
    return round(base - GPU_COST * (gpu_minutes or 0.0), 4)


def terminal(steps: list[dict[str, Any]], still_labels: list[dict[str, Any]], takes: list[dict[str, Any]]
             ) -> dict[tuple[str, int, int], float]:  # fmt: skip
    """The owner's verdict on each attempt's last step: 1 or -1, keyed by (run, shot, step). A human label on the
    picked take judges the shot's latest run, a human still label any run that ended on that still."""
    by_sha = {e["sha"]: 1.0 if e["category"] in GOOD else -1.0 for e in still_labels if e.get("by") == "human"}
    by_shot = {t["shot"]: 1.0 if t["label"] == "good" else -1.0
               for t in takes if t.get("picked") and t.get("label") and t.get("by") == "human"}  # fmt: skip
    last = {(s["run_id"], s["shot"]): s for s in steps}  # steps come oldest run first, in step order
    latest = {shot: (run, shot) for run, shot in last}
    out = {}
    for key, s in last.items():
        reward = by_shot.get(s["shot"]) if latest[s["shot"]] == key else None
        if (reward := by_sha.get(s["still_sha"]) if reward is None else reward) is not None:
            out[(s["run_id"], s["shot"], s["n"])] = reward
    return out
