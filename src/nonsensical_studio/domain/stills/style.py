"""One look per Short: each still's CLIP embedding against the look (the mean of the owner's look shots, or of every
still when none are named). A shot whose look is off is repainted, then animated again."""

import math

# Report only. 9 stills of one Short, owner-judged: the 2 look shots score 0.77 against each other, the 7 off-look
# stills 0.69-0.84 against the look: CLIP embeddings carry the scene more than the painting style, so no threshold
# separates them. A style measure needs more owner-labelled looks than one Short gives.
MIN_LOOK = 0.88


def unit(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def look(embeddings: dict[int, list[float]], shots: list[int]) -> list[float]:
    chosen = [embeddings[s] for s in shots if s in embeddings] or list(embeddings.values())
    return unit([sum(column) / len(chosen) for column in zip(*chosen, strict=True)])


def likeness(embedding: list[float], the_look: list[float]) -> float:
    return round(sum(a * b for a, b in zip(unit(embedding), the_look, strict=True)), 3)
