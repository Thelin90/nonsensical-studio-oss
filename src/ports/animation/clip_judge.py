from pathlib import Path
from typing import Protocol

from models.animation.verdict import Verdict


class ClipJudge(Protocol):
    version: str  # bump when the judge prompt changes, so cached verdicts are judged again

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict: ...
