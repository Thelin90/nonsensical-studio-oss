from nonsensical_studio.domain.stills.still_identity import flagged


def test_stills_below_the_threshold_are_flagged() -> None:
    assert flagged({1: 1.0, 2: 0.5, 3: None, 4: 0.8}, 0.62, reference=1) == [2, 3]
