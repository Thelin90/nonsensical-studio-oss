from nonsensical_studio.domain.animation.clip_quality import problems
from nonsensical_studio.models.animation.clip_score import ClipScore


def test_gate_limits_let_a_small_precise_action_through() -> None:
    drop = ClipScore(regrowth=0.0, head=0.43, motion=0.04, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=0.19)
    assert len(problems(drop)) == 3  # head, barely moves, nothing really moves
    assert problems(drop, {"min_motion": 0.02, "min_peak_motion": 0.15, "max_head": 0.5}) == []


def test_gate_limits_let_a_subject_run_at_the_camera() -> None:
    run = ClipScore(
        regrowth=0.007, head=0.1, motion=0.5, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=1.0, grow=8.5
    )
    assert len(problems(run)) == 2  # red shapes (a brown animal's tongue), grew 8.5x (it comes closer)
    assert problems(run, {"max_grow": 12.0, "max_regrowth": 0.05}) == []


def test_gate_fails_a_take_that_repaints_the_still() -> None:
    ok = dict(regrowth=0.0, head=0.1, motion=1.0, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=2.0)
    assert problems(ClipScore(**ok, restyle=5.8)) == []
    assert any("repainted" in p for p in problems(ClipScore(**ok, restyle=30.4)))


def test_gate_limits_let_a_subject_go_partly_behind_someone() -> None:
    # the animal tugs a person's trousers and its body goes behind his leg
    tug = ClipScore(
        regrowth=0.0, head=0.15, motion=0.45, drift=0.91, aesthetic=5.7, sharpness=0.5, peak_motion=2.0, shrink=0.59
    )
    assert problems(tug) == ["the subject changed shape (shrank to 0.59x)"]
    assert problems(tug, {"min_shrink": 0.5}) == []


def test_gate_catches_the_subject_turning_into_another_look():
    ok = dict(regrowth=0.0, head=0.0, motion=0.2, drift=0.9, aesthetic=6.0, sharpness=0.5, peak_motion=1.5)
    assert problems(ClipScore(**ok, identity_drop=0.15)) == []
    assert any("another look" in p for p in problems(ClipScore(**ok, identity_drop=0.36)))
    assert problems(ClipScore(**ok, identity_drop=0.36), {"max_identity_drop": 0.4}) == []
