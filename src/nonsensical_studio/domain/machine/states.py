"""The machine's topic states, the step that moves each one on, and the daily budget per step."""

STATES = ("idea", "researched", "scripted", "produced", "awaiting_review", "scheduled", "published", "measured",
          "rejected", "failed")  # fmt: skip
FLOW = {  # state -> (the step that moves it on, the state it reaches)
    "idea": ("research", "researched"),
    "researched": ("script", "scripted"),
    "scripted": ("produce", "produced"),
    "produced": ("review", "awaiting_review"),
    "awaiting_review": ("publish", "scheduled"),  # private upload, scheduled public
    "scheduled": ("go_live", "published"),
    "published": ("measure", "measured"),
}
# A target with no audience (a folder) ends at published, meaning exported.
NO_AUDIENCE = FLOW | {"awaiting_review": ("publish", "published")}
DAILY_BUDGET = {"research": 1, "script": 3, "produce": 2, "review": 20, "publish": 6, "go_live": 6, "measure": 20}
MAX_ATTEMPTS = 3  # failed runs of one step before the topic is failed


class Failed(Exception):
    """A step that running again cannot fix (not built yet, budget spent): its topic fails at once, with this error."""


def advance(state: str, audience: bool) -> tuple[str, str] | None:
    """The step that moves the topic on and the state it reaches; None at the end of the flow."""
    if state == "published" and not audience:
        return None
    return (FLOW if audience else NO_AUDIENCE).get(state)


def next_step(state: str, approved: bool, audience: bool) -> str | None:
    """The step to run next; None when done or waiting for the owner's approval."""
    move = advance(state, audience)
    return None if move is None or (state == "awaiting_review" and not approved) else move[0]


def allowed(old: str, new: str) -> bool:
    """A move one step along either flow, back from review to production, or out to rejected or failed."""
    if old in ("rejected", "failed", "measured"):
        return False
    back = ("produced",) if old == "awaiting_review" else ()
    return new in ("rejected", "failed", old, *back) or new in (FLOW.get(old, ("", ""))[1], NO_AUDIENCE[old][1])


def within_budget(step: str, started_today: dict[str, int], budget: dict[str, int] = DAILY_BUDGET) -> bool:
    return started_today.get(step, 0) < budget.get(step, 0)
