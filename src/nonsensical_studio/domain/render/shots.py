"""When each shot starts and ends, and reordering of shots."""

from nonsensical_studio.domain.render.motion import motion_for
from nonsensical_studio.domain.script.sentences import sentence_starts
from nonsensical_studio.models.render.shot import Shot
from nonsensical_studio.models.script.word import Word

END_PADDING = 0.8  # seconds of picture after the last word


def plan_shots(images: list[str], sentences: list[str], words: list[Word], audio_duration: float) -> list[Shot]:
    """One shot per sentence; each starts on the sentence's first spoken word."""
    if len(images) != len(sentences):
        raise ValueError(f"{len(images)} images but {len(sentences)} sentences")
    idx = sentence_starts(sentences, words)
    bounds = [0.0] + [words[i].start for i in idx[1:]] + [round(audio_duration + END_PADDING, 2)]
    shots = []
    for k, image in enumerate(images):
        motion, zoom = motion_for(k)
        shots.append(Shot(image, bounds[k], bounds[k + 1], motion, zoom))
    return shots


def reorder_map(order: list[int], count: int) -> dict[int, int]:
    """New shot number -> old shot number, from `order` (the old shots in their new order; old shots left out
    are dropped). Stubby v3 (2026-12-13): [3, 1, 2, 5, 6, 7, 8, 9, 10] puts the salute first (payoff in frame 1)
    and drops shot 4."""
    if len(set(order)) != len(order):
        raise ValueError(f"a shot appears twice in {order}")
    if not all(1 <= n <= count for n in order):
        raise ValueError(f"shots must be 1..{count}: {order}")
    return {new: old for new, old in enumerate(order, start=1)}
