"""The recurring subject: one reference picture (refs/subject.png) and its traits (refs/subject.yaml).

Every check compares against the same reference, so it must be the right individual: made from the research
(a photo of the real animal), never a generated still that happens to look good. A generated still with a long tail
as the reference made every check accept a long tail.
"""

import re
from typing import Any

OTHER = "another individual than the main character"  # domain words for a still whose subject is not the anchor
SAME = 0.78  # DINOv2 crop likeness to the closest subject shot. On 9 stills the owner judged by eye, the same animal
# scored 0.83 and 0.84, every other one 0.48 to 0.73. The 8B vision model called every one of them the same.
IDENTITY = {"same_subject": True, "other_subject": False}  # the owner's identity labels, the agent's bar
LABELS = IDENTITY | {"good": True, "wrong_subject": False}  # stills-check also reads its older labels
NEGATION = re.compile(r"\b(no|not|never|without|avoid\w*|instead of|nor|don't)\b", re.I)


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
    one free-form judgement: on an animal subject the still judge never flagged big upright ears or a long tail, and
    DINOv2 likeness passed the wrong animal (it mostly sees colour), while a per-trait question caught the ears."""
    must = {f"must_{i}": f"Does the main animal have {t}?" for i, t in enumerate(traits.get("must") or [])}
    never = {f"never_{i}": f"Does the main animal have or show {t}?" for i, t in enumerate(traits.get("never") or [])}
    return must | never


def trusted(questions: dict[str, str], reference_answers: dict[str, Any]) -> dict[str, str]:
    """Only the questions that the reference picture itself answers right: the 8B model failed 3 of 5 "must" traits
    on an animal's own reference, and one "never" trait fired even on the real photo."""
    expected = {k: k.startswith("must_") for k in questions}
    return {k: q for k, q in questions.items() if reference_answers.get(k) is expected[k]}


def wrong_traits(traits: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    """The traits a still gets wrong, from the answers to trait_questions."""
    missing = [f"missing {t}" for i, t in enumerate(traits.get("must") or []) if answers.get(f"must_{i}") is False]
    shown = [f"has {t}" for i, t in enumerate(traits.get("never") or []) if answers.get(f"never_{i}") is True]
    return missing + shown


def not_anchor(scores: list[float | None], bar: float = SAME) -> str:
    """Empty when the still's subject is the anchor's individual (or not in the picture), else the wrong trait."""
    best = max((x for x in scores if x is not None), default=None)
    return "" if best is None or best >= bar else f"{OTHER} (likeness {best:.2f} to the subject shots, below {bar})"


def fit_bar(same: list[float], other: list[float], fallback: float) -> tuple[float, str]:
    """The likeness bar from the owner's labels: the midpoint when every same still beats every other one, else the
    fallback. Never at or below an other individual's likeness: missing one costs more than one more swap."""
    floor = round(max(other) + 0.01, 4) if other else 0.0
    if same and other and min(same) > max(other):
        bar = max(floor, round((min(same) + max(other)) / 2, 4))
        return bar, f"from {len(same)} same and {len(other)} other labels"
    why = "labels overlap" if same and other else f"no {'same' if other else 'other'} labels" if same or other else ""
    return max(floor, fallback), f"(fallback: {why or 'no labels'})"


def subject_edit(traits: dict[str, Any], wrong: list[str]) -> str:
    """The still edit for wrong traits, built in code from the traits: a free-form instruction from the agent once
    moved a kept scene to another place while the subject stayed wrong (2026-12-24). Each wrong trait leads with its
    matching `must` trait (same body part): a long "look like picture 2" list left big ears unchanged in 5 edits."""
    must, fixes = traits.get("must") or [], dict[str, None]()  # once each, in order
    for w in wrong:
        words = {x for x in w.lower().split() if len(x) > 3}
        good = next((m for m in must if words & {x for x in m.lower().split() if len(x) > 3}), "")
        if w.startswith(OTHER):
            fixes["Repaint the animal as the exact individual in picture 2: its coat pattern, leg colours, face "
                  "markings and build."] = None  # fmt: skip
        elif good:  # a trait with no matching must is left to the right look below: models draw the words they read
            fixes[f"Change only this: replace {w.removeprefix('has ')} with {good}."] = None
    return (
        " ".join(fixes) + f" The animal in picture 2 shows the right look: {'; '.join(must)}. "
        "Keep its pose, the scene, the people and the painted style exactly the same."
    )


def positive(text: str) -> str:
    """Only the clauses that say what the picture shows: image models draw the words they read, so "no comic lines"
    drew comic lines (Qwen-Image-Edit, FLUX and H3 guides all prompt positively)."""
    clauses = re.split(r"(?<=[,;.])\s+", text.strip())
    kept = " ".join(c for c in clauses if not NEGATION.search(c)).strip(" ,;")
    return kept + "." if kept and kept[-1] not in ".!?" else kept


def pose_accepted(likeness: float | None, others: list[float], faults: list[str], near: list[float]) -> str:
    """Empty when a pose picture may join the subject shots, else why not. It must pass the trait checks, match the
    subject shots at least as well as the best labelled other individual did, and every labelled other must score
    below that against the pose itself. In one pose only, the right subject standing scored 0.58 to 0.64 while other
    individuals reached 0.73. Without a labelled other there is no bar."""
    if not others:
        return "no labelled other individual to set the bar"
    if faults or likeness is None:
        return "; ".join(faults) or "subject not found"
    if likeness < max(others):
        return f"likeness {likeness:.2f} below {max(others):.2f} of another individual"
    return f"another individual scores {max(near):.2f} against this pose" if near and max(near) >= likeness else ""


def _same(must: list[str]) -> str:
    return (f"the same individual, {'; '.join(must) or 'as shown'}, at its full adult size and build, with its coat "
            "colours and pattern, leg colours and face markings")  # fmt: skip


def pose_text(must: list[str], pose: str = "") -> str:
    """The main character in a new pose: from pose words (the crop is the only image) or from a real picture's pose
    (image 1) with the crop as image 2. Qwen-Image-Edit-2511 reads its pictures in order."""
    if pose:
        return f"The animal from the first image {pose.strip()}: {_same(must)}. Its whole body in frame."
    return (
        f"The animal from the second image in the exact pose and framing of the subject in the first image: "
        f"{_same(must)}. Keep the pose, the camera angle and the place of the first image."
    )


def swap_text(must: list[str]) -> str:
    """The main character painted into the still from its subject crop, everything else kept. Qwen-Image-Edit-2511
    reads its pictures in order; a long style redraw kept the still's own animal."""
    return (
        f"Replace the animal in the first image with the animal from the second image: {_same(must)}. Keep everything "
        "else in the first image the same: the people, their clothes, the place, the composition and the painted style."
    )


def redraw_text(scene: str, line: str, must: list[str], fix: str) -> str:
    """A redraw of the shot's own scene (Picture 1) in the look of Picture 2, with the subject of Picture 3, showing
    the moment its line tells. Each picture has one role: a redraw from the look shot copied its scene."""
    return (
        "Repaint Picture 1 in the painting style of Picture 2: its brushwork, soft shading, muted colours and thin "
        f"lines. Keep the composition, poses and people of Picture 1. The scene: {positive(scene)} It shows the moment "
        f'"{line.strip()}" The animal is the individual in Picture 3: {"; ".join(must) or "as shown"}. {positive(fix)}'
    ).strip()


def reference_shot(value: str) -> int:
    """The shot number a --reference value names, or 0 when it names a file (refs/subject.png, a photo)."""
    return int(value) if value.isdigit() else 0
