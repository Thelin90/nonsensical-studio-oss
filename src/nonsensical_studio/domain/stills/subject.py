"""The recurring subject: one reference picture (refs/subject.png) and its traits (refs/subject.yaml).

Every check compares against the same reference, so it must be the right individual: made from the research
(a photo of the real animal), never a generated still that happens to look good. A generated still with a long tail
as the reference made every check accept a long tail (Stubby, 2026-12-24).
"""

from typing import Any


def traits_text(traits: dict[str, Any]) -> str:
    """subject.yaml -> the rule lines the still and take judges read. Keys: must (list), never (list)."""
    lines = []
    if must := traits.get("must"):
        lines.append("The recurring subject must have, in every picture: " + "; ".join(must) + ".")
    if never := traits.get("never"):
        lines.append("The recurring subject must never show: " + "; ".join(never) + " (wrong_subject, severity 3).")
    return "\n".join(lines)


def reference_shot(value: str) -> int:
    """The shot number a --reference value names, or 0 when it names a file (refs/subject.png, a photo)."""
    return int(value) if value.isdigit() else 0
