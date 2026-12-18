from pathlib import Path
from typing import Protocol


class VoiceSynthesizer(Protocol):
    def synthesize(self, text: str, out: Path, seed: int = 7) -> None: ...
