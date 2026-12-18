from pathlib import Path
from typing import Protocol


class ImageEditor(Protocol):
    def edit(self, image: Path, instruction: str, seed: int, out: Path, references: tuple[Path, ...] = ()) -> None: ...
