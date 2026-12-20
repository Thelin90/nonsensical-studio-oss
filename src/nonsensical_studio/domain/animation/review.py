"""Owner review notes: '0:31 nothing moves' -> which shot that was."""

import re

from nonsensical_studio.models.render.timeline import Timeline


def parse_time(text: str) -> float:
    """'0:31', '1:19', '0.31' (dictated) or '31' -> seconds."""
    match = re.fullmatch(r"(\d+)[:.](\d{1,2}(?:\.\d+)?)|(\d+(?:\.\d+)?)", text.strip())
    if not match:
        raise ValueError(f"not a time: {text!r}")
    if match.group(3):
        return float(match.group(3))
    return int(match.group(1)) * 60 + float(match.group(2))


def shot_at(seconds: float, timeline: Timeline) -> int:
    """1-based shot on screen at this time (the later shot wins inside a crossfade's second half)."""
    for index, shot in enumerate(timeline.shots, start=1):
        if shot.start <= seconds < shot.end:
            return index
    return len(timeline.shots)
