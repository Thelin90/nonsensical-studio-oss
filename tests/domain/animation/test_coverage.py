from nonsensical_studio.domain.animation.coverage import still_shots
from nonsensical_studio.models.render.motion import Motion
from nonsensical_studio.models.render.shot import Shot


def test_coverage_gate_flags_long_stills_unless_intentional() -> None:
    m = next(iter(Motion))
    shots = [Shot("a", 0, 5, m, clip="c.mp4"), Shot("b", 5, 10, m), Shot("c", 10, 11.5, m), Shot("d", 11.5, 16, m)]
    assert still_shots(shots, intentional={4}) == [2]
