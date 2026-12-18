from pathlib import Path
from typing import Protocol


class ThumbnailRenderer(Protocol):
    def render(self, image: Path, lines: list[str], out: Path) -> None: ...
