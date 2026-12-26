"""Owner review notes: '0:31 nothing moves' -> which shot that was."""

import re

from nonsensical_studio.models.render.timeline import Timeline


def parse_time(text: str) -> float:
    """'0:31', '1:19', '0.31' (dictated) or '31' -> seconds."""
    match = re.fullmatch(r"(\d+)[:.](\d{1,2}(?:\.\d+)?)|(\d+(?:\.\d+)?)", text.strip())
    if not match:
        raise ValueError(f"not a time: {text!r}")
    m, s, plain = match.groups()
    return float(plain) if plain else int(m) * 60 + float(s)


def shot_at(seconds: float, timeline: Timeline) -> int:
    """1-based shot on screen at this time (the later shot wins inside a crossfade's second half)."""
    for index, shot in enumerate(timeline.shots, start=1):
        if shot.start <= seconds < shot.end:
            return index
    return len(timeline.shots)
