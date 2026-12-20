from pathlib import Path
from typing import Protocol

from nonsensical_studio.models.render.timeline import Timeline


class VideoRenderer(Protocol):
    def render(self, timeline: Timeline, workdir: Path, out: Path) -> None: ...
