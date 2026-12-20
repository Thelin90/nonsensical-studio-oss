"""Coverage gate (owner review of Stubby, 2026-12-13): ten notes were just "is still". In the animated Short every
shot longer than a moment must move, unless animate.json marks it "intentional_still" (a chart, a portrait)."""

from nonsensical_studio.models.render.shot import Shot

MAX_STILL_SECONDS = 2.0


def still_shots(shots: list[Shot], intentional: set[int], max_seconds: float = MAX_STILL_SECONDS) -> list[int]:
    """1-based shots that would play as a still for longer than max_seconds without being marked intentional."""
    return [
        n for n, s in enumerate(shots, start=1) if s.clip is None and s.duration > max_seconds and n not in intentional
    ]
