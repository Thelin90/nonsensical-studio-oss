"""People who are not in the still: a person walking into the take, or one fading like a ghost (report only)."""

from typing import Any

Box = list[float]  # [score, x0, y0, x1, y1], coordinates as a share of the picture (people_worker.py)

MIN_SCORE = 0.3  # a detection counts as a person from here
SAME = 0.5  # overlap (IoU) of two boxes of one person: OWLv2 often boxes a person twice
FADE = 0.5  # a person below this share of their score in the still is fading
EDGE = 0.03  # a box this close to the border is walking out of the frame
RUN = 2  # sampled frames in a row before a finding counts: one weak frame is jitter


def iou(a: Box, b: Box) -> float:
    w, h = min(a[3], b[3]) - max(a[1], b[1]), min(a[4], b[4]) - max(a[2], b[2])
    inter = max(w, 0.0) * max(h, 0.0)
    return inter / ((a[3] - a[1]) * (a[4] - a[2]) + (b[3] - b[1]) * (b[4] - b[2]) - inter or 1.0)


def people(boxes: list[Box]) -> list[Box]:
    """One box per person: the strongest of each overlapping group above MIN_SCORE."""
    kept: list[Box] = []
    for box in sorted(boxes, reverse=True):
        if box[0] >= MIN_SCORE and all(iou(box, k) < SAME for k in kept):
            kept.append(box)
    return kept


def _step(a: Box, b: Box) -> float:
    """How far b's centre is from a's, in a's widths across and half heights down: up to 1 is the same person moving
    between sampled frames (a walk moves about one body width in half a second)."""
    return max(abs(a[1] + a[3] - b[1] - b[3]) / 2 / (a[3] - a[1]), abs(a[2] + a[4] - b[2] - b[4]) / (a[4] - a[2]))


def _at_edge(box: Box) -> bool:
    return min(box[1], box[2]) < EDGE or max(box[3], box[4]) > 1 - EDGE


def _run(flags: list[bool]) -> int | None:
    """Where the first RUN flags in a row start."""
    return next((i for i in range(len(flags) - RUN + 1) if all(flags[i : i + RUN])), None)


def appeared(still: list[Box], frames: list[list[Box]], times: list[float]) -> list[dict[str, Any]]:
    """More people than in the still for RUN sampled frames in a row."""
    base, counts = len(people(still)), [len(people(f)) for f in frames]
    if (i := _run([c > base for c in counts])) is None:
        return []
    return [{"at": times[i], "what": f"a person appears who is not in the still ({counts[i]} people, still {base})"}]


def faded(still: list[Box], frames: list[list[Box]], times: list[float]) -> list[dict[str, Any]]:
    """A person of the still whose score falls below FADE of it, or who is lost, away from the border."""
    found = []
    for person in people(still):
        box, flags, scores = person, [], []
        for boxes in frames:
            match = min(boxes, key=lambda b: _step(box, b), default=None)
            if match and _step(box, match) <= 1:
                box = match
                flags.append(match[0] < FADE * person[0] and not _at_edge(match))
            else:  # lost: walked out if it was last seen at the border
                flags.append(not _at_edge(box))
            scores.append(box[0] if box is match else 0.0)
        if (i := _run(flags)) is not None:
            what = f"a person fades or turns translucent (score {scores[i]:.2f}, still {person[0]:.2f})"
            found.append({"at": times[i], "what": what})
    return found


def people_faults(still: list[Box], frames: list[list[Box]], times: list[float]) -> list[dict[str, Any]]:
    """Every finding, earliest first, with its time in the take in seconds."""
    return sorted(appeared(still, frames, times) + faded(still, frames, times), key=lambda f: f["at"])
