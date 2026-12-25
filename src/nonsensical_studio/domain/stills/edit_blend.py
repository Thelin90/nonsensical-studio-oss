"""Which pixels of an edited still to keep: the subject, and what changed around it. The rest stays the original.

An image edit redraws the whole picture, so the scene drifts softer or grainier from shot to shot. Blending keeps
every shot's scene at the quality of its own original still.
"""

import numpy as np


def edit_region(
    subject_before: np.ndarray, subject_after: np.ndarray, box_before: np.ndarray, changed: np.ndarray
) -> np.ndarray:
    """Bool mask of the pixels to take from the edit.

    The subject in either picture comes from the edit. Inside the subject's box in the original, changed pixels
    come from the edit too: they hold thin parts the subject mask misses, such as a removed tail.
    """
    return subject_before | subject_after | (box_before & changed)


def blend(original: np.ndarray, edited: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Edited where alpha is 1, original where it is 0. alpha is [height, width] in 0..1."""
    a = alpha[..., None] if original.ndim == 3 else alpha
    return (edited.astype(np.float32) * a + original.astype(np.float32) * (1 - a)).round().astype(original.dtype)


QUALITY_BAND = 1.5  # a still this many times sharper or softer than its original was redrawn as a whole picture


def sharpness(gray: np.ndarray) -> float:
    """Variance of the Laplacian: high for crisp detail and grain, low for a soft picture."""
    g = gray.astype(np.float32)
    lap = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def quality_drifted(original: float, still: float, band: float = QUALITY_BAND) -> bool:
    """The still's sharpness left the band around its original's: the scene needs restoring."""
    return not original / band <= still <= original * band
