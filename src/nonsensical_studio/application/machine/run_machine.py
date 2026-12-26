"""One step of the machine: the oldest topic with a step to run runs it, and the store records the result."""

from nonsensical_studio.domain.machine.states import (
    DAILY_BUDGET,
    MAX_ATTEMPTS,
    Failed,
    advance,
    next_step,
    within_budget,
)
from nonsensical_studio.ports import MachineStore, Step


def run_once(store: MachineStore, steps: dict[str, Step], audience: bool = False,
             budget: dict[str, int] = DAILY_BUDGET) -> str:  # fmt: skip
    """Run one step and say what happened. Failed fails its topic; any other error retries on the next call."""
    today = store.started_today()
    for row in store.topics():
        topic, state = row["topic"], row["state"]
        step = next_step(state, row["approved"], audience)
        if step is None or not within_budget(step, today, budget):
            continue
        _, reached = advance(state, audience) or ("", state)
        run = store.start(topic, step)
        try:
            result = steps.get(step, _not_built)(topic)
        except Failed as e:
            store.finish(run, topic, state, "failed", error=str(e))
            return f"{topic} {step}: {e} -> failed"
        except Exception as e:  # one failed run; the step runs again on the next call
            error = f"{type(e).__name__}: {str(e)[-200:]}"
            final = "failed" if row["attempts"] + 1 >= MAX_ATTEMPTS else state
            store.finish(run, topic, state, final, error=error)
            return f"{topic} {step}: {error} -> {final}"
        store.finish(run, topic, state, reached, result)
        return f"{topic} {step}: {result} -> {reached}"
    return "nothing to run: every topic is done, waiting for review, or over today's budget"


def _not_built(topic: str) -> str:
    raise Failed("not built yet")
