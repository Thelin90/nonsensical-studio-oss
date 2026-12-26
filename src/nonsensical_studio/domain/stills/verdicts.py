"""When a still passes its line: a question (the hook) cannot be shown, so its caption mismatch is reported only."""

from nonsensical_studio.models.animation.verdict import Verdict


def passes(v: Verdict, line: str) -> bool:
    return v.passed or (line.rstrip().endswith("?") and set(v.categories) == {"caption_mismatch"})
