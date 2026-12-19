from pathlib import Path
from typing import Protocol

from models.script.word import Word


class Transcriber(Protocol):
    def transcribe(self, audio: Path) -> list[Word]: ...
