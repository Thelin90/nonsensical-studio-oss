"""A stock narrator voice: Kokoro on the Mac GPU."""

import subprocess
from pathlib import Path

from nonsensical_studio.config import VENV_BIN, VOICE_LANG, VOICE_MODEL, VOICE_NAME, VOICE_SPEED, tool_env


class KokoroVoice:
    """Kokoro-82M (Apache 2.0) text-to-speech on the Mac GPU via mlx-audio."""

    def __init__(self, voice: str = VOICE_NAME, lang: str = VOICE_LANG, speed: float = VOICE_SPEED) -> None:
        self.voice, self.lang, self.speed = voice, lang, speed

    def synthesize(self, text: str, out: Path, seed: int = 7) -> None:  # Kokoro is deterministic; seed unused
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(VENV_BIN / "mlx_audio.tts.generate"),
            "--model", VOICE_MODEL,
            "--voice", self.voice,
            "--lang_code", self.lang,
            "--speed", str(self.speed),
            "--text", text,
            "--output_path", str(out.parent),
            "--file_prefix", out.stem,
            "--join_audio",
            "--audio_format", "wav",
        ]  # fmt: skip
        result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True)
        if result.returncode != 0 or not out.exists():
            raise RuntimeError(f"voice generation failed: {result.stderr[-800:]}")
