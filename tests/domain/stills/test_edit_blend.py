import numpy as np

from nonsensical_studio.domain.stills.edit_blend import blend, edit_region, quality_drifted, sharpness


def _mask(h: int, w: int, y0: int, y1: int, x0: int, x1: int) -> np.ndarray:
    m = np.zeros((h, w), bool)
    m[y0:y1, x0:x1] = True
    return m


def test_edit_region_takes_both_subjects_and_changes_inside_the_original_box() -> None:
    before, after = _mask(10, 10, 2, 5, 2, 5), _mask(10, 10, 3, 6, 3, 6)
    box = _mask(10, 10, 1, 8, 1, 8)
    changed = np.zeros((10, 10), bool)
    changed[7, 7] = True  # a thin tail the subject mask missed
    changed[0, 9] = True  # the edit redrew the background outside the box
    region = edit_region(before, after, box, changed)
    assert region[3, 3] and region[5, 5] and region[7, 7]
    assert not region[0, 9]


def test_blend_keeps_the_original_outside_the_mask() -> None:
    original = np.full((4, 4, 3), 10, np.uint8)
    edited = np.full((4, 4, 3), 200, np.uint8)
    alpha = np.zeros((4, 4), np.float32)
    alpha[0, 0], alpha[1, 1] = 1.0, 0.5
    out = blend(original, edited, alpha)
    assert out[0, 0, 0] == 200 and out[1, 1, 0] == 105 and out[3, 3, 0] == 10
    assert out.dtype == np.uint8


def test_sharpness_is_higher_for_detail() -> None:
    flat = np.full((8, 8), 100, np.uint8)
    checker = (np.indices((8, 8)).sum(0) % 2 * 255).astype(np.uint8)
    assert sharpness(flat) == 0.0 < sharpness(checker)


def test_quality_drifted_outside_the_band() -> None:
    assert not quality_drifted(1000, 1180)  # a mild change stays
    assert quality_drifted(808, 282)  # softer after a whole-picture edit
    assert quality_drifted(312, 3455)  # grainier after a whole-picture edit
