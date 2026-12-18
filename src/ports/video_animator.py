from pathlib import Path
from typing import Protocol


class VideoAnimator(Protocol):
    def animate(self, image: Path, prompt: str, seed: int, out: Path, frames: int) -> None: ...
