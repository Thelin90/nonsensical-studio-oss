from dataclasses import dataclass

from nonsensical_studio.models.render.motion import Motion


@dataclass(frozen=True)
class Shot:
    """One still picture on screen from start to end, with camera motion."""

    image: str
    start: float
    end: float
    motion: Motion
    zoom: float = 0.12  # how far the camera moves (0.12 = 12%)
    clip: str | None = None  # animated version of the picture (Wan 2.2); used instead of the still

    @property
    def duration(self) -> float:
        return self.end - self.start
