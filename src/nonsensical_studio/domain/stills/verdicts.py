"""When a still passes its line. A question (the hook) cannot be shown, so its caption mismatch is reported only.
With trait questions, the traits decide the subject (checked against the reference): the judge's call is reported."""

from nonsensical_studio.models.animation.verdict import Verdict


def passes(v: Verdict, line: str, traits: bool = False) -> bool:
    ignored = ({"caption_mismatch"} if line.rstrip().endswith("?") else set()) | (
        {"wrong_subject"} if traits else set()
    )
    return v.passed or bool(v.categories) and set(v.categories) <= ignored
