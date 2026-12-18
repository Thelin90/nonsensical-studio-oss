from dataclasses import dataclass

from models.caption import Caption
from models.hook import Hook
from models.shot import Shot


@dataclass(frozen=True)
class Timeline:
    """Everything a renderer needs to draw the final video."""

    shots: list[Shot]
    captions: list[Caption]
    hook: Hook | None
    audio: str
    duration: float
    music: str | None = None  # background bed, mixed under the narration
