from nonsensical_studio.domain.project.memory import fits, needed_gb


def test_a_model_needs_its_peak_plus_headroom_capped_by_the_machine():
    assert needed_gb(10.0, 24.0) == 13.0
    assert needed_gb(27.8, 24.0) == 24.0 * 0.85  # larger than the Mac: runs with everything else unloaded
    assert fits(14.0, 10.0, 24.0) and not fits(12.0, 10.0, 24.0)
