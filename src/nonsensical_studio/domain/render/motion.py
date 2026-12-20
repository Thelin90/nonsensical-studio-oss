"""Camera motion for each still."""

from nonsensical_studio.models.render.motion import Motion

OPENING_ZOOM = 0.25
DEFAULT_ZOOM = 0.12
_CYCLE = [Motion.ZOOM_IN, Motion.ZOOM_OUT, Motion.PAN]


def motion_for(index: int) -> tuple[Motion, float]:
    """Opening shot gets a strong eased zoom (hook); the rest cycle in, out, pan."""
    if index == 0:
        return Motion.EASED_ZOOM_IN, OPENING_ZOOM
    return _CYCLE[index % 3], DEFAULT_ZOOM
