from pathlib import Path
from typing import Protocol


class MediaProbe(Protocol):
    def duration(self, media: Path) -> float: ...
