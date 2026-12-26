from nonsensical_studio.domain.stills.marks import stray_marks


def test_stray_marks_keeps_small_confident_boxes_at_the_edge() -> None:
    hits = [
        (0.39, (790.0, 960.0, 940.0, 990.0)),  # a signature in the bottom corner
        (0.30, (400.0, 450.0, 600.0, 520.0)),  # writing in the middle: a sign in the scene
        (0.08, (30.0, 960.0, 250.0, 990.0)),  # too unsure
        (0.20, (0.0, 0.0, 1000.0, 990.0)),  # the whole picture
        (0.17, (910.0, 220.0, 940.0, 240.0)),  # a badge at the side, inside the scene
    ]
    assert stray_marks(hits, 1000, 1000) == [(790.0, 960.0, 940.0, 990.0)]
