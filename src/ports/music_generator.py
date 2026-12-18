from pathlib import Path
from typing import Protocol


class MusicGenerator(Protocol):
    """Instrumental background music from a style description."""

    def generate(self, style: str, seconds: float, seed: int, out: Path) -> None: ...
