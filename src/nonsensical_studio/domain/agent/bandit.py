"""Thompson sampling over the agent's options: which fix a failing still gets, and how many seeds a redraw draws.

Beta posteriors per (decision, context bucket, arm). The ladder's guidance sits in the prior, the initial value
estimate (Sutton and Barto 17.4, eq. 17.11): its arm gets 5 pseudo-wins and every other arm 5 pseudo-losses, so with
no evidence the ladder's arm wins all but about 1 in 900 draws per rival arm. Older evidence fades by DISCOUNT per
update in its bucket, a recency-weighted average for a nonstationary problem (2.5). The bandit learns from outcomes
only (check passed, GPU cost, the owner's terminal label), never from the shaped step reward, which is for analysis.
"""

import random
from collections.abc import Callable
from typing import Any

from nonsensical_studio.domain.agent.rl import GPU_COST

PRIOR = 5.0
DISCOUNT = 0.95
DRAWS = 500  # Monte Carlo draws for a propensity
Evidence = dict[tuple[str, str, str], tuple[float, float]]  # (decision, bucket, arm) -> (wins, losses)


def posterior(ev: Evidence, decision: str, bucket: str, arm: str, ladder: str) -> tuple[float, float]:
    wins, losses = ev.get((decision, bucket, arm), (0.0, 0.0))
    lead = PRIOR if arm == ladder else 0.0
    return 1 + lead + wins, 1 + PRIOR - lead + losses


def _draw(ev: Evidence, d: dict[str, Any], rng: random.Random) -> str:
    return max(d["arms"], key=lambda a: rng.betavariate(*posterior(ev, d["decision"], d["bucket"], a, d["ladder"])))


def probabilities(ev: Evidence, d: dict[str, Any], rng: random.Random | None = None) -> dict[str, float]:
    """The chance Thompson sampling picks each allowed arm of decision d ({decision, bucket, arms, ladder}).
    Each arm starts at one draw, so a logged arm never has probability 0."""
    rng, counts = rng or random.Random(0), dict.fromkeys(d["arms"], 1)
    for _ in range(DRAWS):
        counts[_draw(ev, d, rng)] += 1
    return {a: n / (DRAWS + len(counts)) for a, n in counts.items()}


def choose(ev: Evidence, d: dict[str, Any], rng: random.Random) -> tuple[str, float]:
    """One Thompson draw among the allowed arms, and its propensity."""
    arm = _draw(ev, d, rng)
    return arm, probabilities(ev, d, random.Random(rng.random()))[arm]


def update(ev: Evidence, decision: str, bucket: str, arm: str, reward: float, discount: float = DISCOUNT) -> Evidence:
    """Fade the bucket's evidence, then add a reward in [0, 1] as a fractional win and loss."""
    out = {k: (w * discount, lo * discount) if k[:2] == (decision, bucket) else (w, lo) for k, (w, lo) in ev.items()}
    wins, losses = out.get((decision, bucket, arm), (0.0, 0.0))
    return out | {(decision, bucket, arm): (wins + reward, losses + 1 - reward)}


def option_reward(passed: bool, gpu_minutes: float | None) -> float:
    """A fix pays 1 when the next still check passes, less its GPU minutes."""
    return max(0.0, float(passed) - GPU_COST * (gpu_minutes or 0.0))


def logged(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every logged choice with its reward: did the still pass the check after it? A check's verdict is the next
    step's still_ok. A shot that ended before its check counts as a fail, so does an attempt the owner labelled bad."""
    bad = {(s["run_id"], s["shot"]) for s in steps if (s.get("terminal_reward") or 0) < 0}
    out = []
    for i, s in enumerate(steps):
        same = [t for t in steps[i + 1 :] if (t["run_id"], t["shot"]) == (s["run_id"], s["shot"])]
        check = next((j for j, t in enumerate(same) if t["tool"] == "check_still"), None)
        after = same[check + 1]["state"] or {} if check is not None and check + 1 < len(same) else {}
        passed = after.get("still_ok") is True and (s["run_id"], s["shot"]) not in bad
        reward = option_reward(passed, s.get("gpu_minutes"))
        out += [d | {"reward": reward} for d in s.get("decisions") or []]
    return out


def replay(choices: list[dict[str, Any]]) -> Evidence:
    """The evidence rebuilt from every logged choice in order, so the owner's labels reach it."""
    ev: Evidence = {}
    for d in choices:
        ev = update(ev, d["decision"], d["bucket"], d["arm"], d["reward"])
    return ev


def ips(choices: list[dict[str, Any]], policy: Callable[[dict[str, Any]], dict[str, float]]) -> float:
    """Inverse propensity scoring: the mean reward the policy would have earned on the logged choices."""
    return sum(policy(d).get(d["arm"], 0.0) / d["propensity"] * d["reward"] for d in choices) / max(len(choices), 1)
