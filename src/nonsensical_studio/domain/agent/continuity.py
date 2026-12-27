"""The continuity judge's rules: which open findings re-open a shot, and when the Short may render."""

from typing import Any

EVENTS = {"edit_still": "still_changed", "animate": "take_picked"}  # agent tools whose result the judge reads
REOPENS = 2  # a finding re-opens its shot at most twice per run, then it goes to the owner's open list


def reopen(findings: list[dict[str, Any]], reopened: dict[int, int]) -> tuple[set[int], list[dict[str, Any]]]:
    """Shots to redo now, and the findings left for the owner because their shot was re-opened REOPENS times."""
    shots = {f["shot"] for f in findings}
    return {s for s in shots if reopened.get(s, 0) < REOPENS}, [
        f for f in findings if reopened.get(f["shot"], 0) >= REOPENS
    ]
