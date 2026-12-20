from nonsensical_studio.adapters.animation.wan_animator import frames_at


def test_a14b_frames_keep_the_clip_length_at_16_fps() -> None:
    assert frames_at(121, 16) == 81 and frames_at(49, 16) == 33 and frames_at(121, 24) == 121
