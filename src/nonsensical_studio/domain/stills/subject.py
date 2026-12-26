"""The recurring subject: one reference picture (refs/subject.png) and its traits (refs/subject.yaml).

Every check compares against the same reference, so it must be the right individual: made from the research
(a photo of the real animal), never a generated still that happens to look good. A generated still with a long tail
as the reference made every check accept a long tail (Stubby, 2026-12-24).
"""

from typing import Any


def traits_text(traits: dict[str, Any]) -> str:
    """subject.yaml -> the rule lines the still and take judges read. Keys: must (list), never (list)."""
    must, never = traits.get("must"), traits.get("never")
    lines = [
        f"The recurring subject must have, in every picture: {'; '.join(must)}." if must else "",
        f"The recurring subject must never show: {'; '.join(never)} (wrong_subject, severity 3)." if never else "",
    ]
    return "\n".join(x for x in lines if x)  # fmt: skip


def trait_questions(traits: dict[str, Any]) -> dict[str, str]:
    """One yes/no question per trait, for the vision model. A question per trait is answered far more reliably than
    one free-form judgement: on a dog subject the still judge never flagged big upright ears or a long tail, and DINOv2
    likeness passed the wrong dog (it mostly sees colour), while a per-trait question caught the ears (2026-12-24)."""
    must = {f"must_{i}": f"Does the main animal have {t}?" for i, t in enumerate(traits.get("must") or [])}
    never = {f"never_{i}": f"Does the main animal have or show {t}?" for i, t in enumerate(traits.get("never") or [])}
    return must | never


def trusted(questions: dict[str, str], reference_answers: dict[str, Any]) -> dict[str, str]:
    """Only the questions that the reference picture itself answers right: the 8B model failed 3 of 5 "must" traits
    on a dog's own reference, and one "never" trait fired even on the real photo (2026-12-24)."""
    expected = {k: k.startswith("must_") for k in questions}
    return {k: q for k, q in questions.items() if reference_answers.get(k) is expected[k]}


def wrong_traits(traits: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    """The traits a still gets wrong, from the answers to trait_questions."""
    missing = [f"missing {t}" for i, t in enumerate(traits.get("must") or []) if answers.get(f"must_{i}") is False]
    shown = [f"has {t}" for i, t in enumerate(traits.get("never") or []) if answers.get(f"never_{i}") is True]
    return missing + shown


def subject_edit(traits: dict[str, Any], wrong: list[str]) -> str:
    """The still edit for wrong traits, built in code from the traits: a free-form instruction from the agent once
    moved a kept scene to another place while the subject stayed wrong (2026-12-24). Each wrong trait leads with its
    matching `must` trait (same body part): a long "look like picture 2" list left big ears unchanged in 5 edits."""
    must = traits.get("must") or []
    fixes = []
    for w in wrong:
        words = {x for x in w.lower().split() if len(x) > 3}
        good = next((m for m in must if words & {x for x in m.lower().split() if len(x) > 3}), "")
        fixes.append(f"Change only this: replace {w.removeprefix('has ')} with {good}." if good else f"Fix: {w}.")
    return (
        " ".join(fixes) + f" The animal in picture 2 shows the right look: {'; '.join(must)}. "
        "Keep its pose, the scene, the people and the painted style exactly the same."
    )


def reference_shot(value: str) -> int:
    """The shot number a --reference value names, or 0 when it names a file (refs/subject.png, a photo)."""
    return int(value) if value.isdigit() else 0
