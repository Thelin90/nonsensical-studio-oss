from nonsensical_studio.domain.stills.style import MIN_LOOK, likeness, look


def test_the_look_comes_from_the_look_shots_or_from_every_still() -> None:
    vectors = {1: [1.0, 0.0], 2: [0.9, 0.1], 3: [0.0, 1.0]}
    assert likeness(vectors[2], look(vectors, [1])) >= MIN_LOOK > likeness(vectors[3], look(vectors, [1]))
    assert look(vectors, []) == look(vectors, [1, 2, 3])
