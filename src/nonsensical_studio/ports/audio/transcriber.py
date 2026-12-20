from pathlib import Path
from typing import Protocol

from nonsensical_studio.models.script.word import Word


class Transcriber(Protocol):
    def transcribe(self, audio: Path) -> list[Word]: ...
