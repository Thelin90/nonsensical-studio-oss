"""When each word is spoken: faster-whisper word timings."""

import subprocess
from pathlib import Path

import numpy as np

from nonsensical_studio.config import WHISPER_MODEL
from nonsensical_studio.models.script.word import Word


class WhisperTranscriber:
    """Word-level timings with faster-whisper. Audio is decoded by ffmpeg (avoids an `av` version clash)."""

    def __init__(self, model: str = WHISPER_MODEL) -> None:
        self.model_name = model

    def transcribe(self, audio: Path) -> list[Word]:
        from faster_whisper import WhisperModel  # heavy import, only when used

        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(audio), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
            capture_output=True,
            check=True,
        ).stdout
        samples = np.frombuffer(raw, dtype=np.float32)
        model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(samples, word_timestamps=True, language="en")
        return [Word(w.word.strip(), round(w.start, 2), round(w.end, 2)) for s in segments for w in (s.words or [])]
