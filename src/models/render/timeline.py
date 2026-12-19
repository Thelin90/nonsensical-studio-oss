from dataclasses import dataclass

from models.render.caption import Caption
from models.render.hook import Hook
from models.render.shot import Shot


@dataclass(frozen=True)
class Timeline:
    """Everything a renderer needs to draw the final video."""

    shots: list[Shot]
    captions: list[Caption]
    hook: Hook | None
    audio: str
    duration: float
    music: str | None = None  # background bed, mixed under the narration
