from pathlib import Path
from typing import Protocol

from nonsensical_studio.models.animation.clip_score import ClipScore


class ClipScorer(Protocol):
    def score(self, clip: Path, source: Path) -> ClipScore: ...
