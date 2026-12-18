from enum import Enum


class Motion(Enum):
    """How the camera moves over a still picture."""

    EASED_ZOOM_IN = "eased_zoom_in"  # opening shot: fast at first, then settling
    ZOOM_IN = "zoom_in"
    ZOOM_OUT = "zoom_out"
    PAN = "pan"
