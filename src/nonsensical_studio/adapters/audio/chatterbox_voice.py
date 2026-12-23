"""The narrator: Chatterbox voice cloning, run through chatterbox_worker.py."""

import subprocess
import tempfile
from pathlib import Path

from nonsensical_studio.config import (
    CHATTERBOX_CFG,
    CHATTERBOX_DIR,
    CHATTERBOX_EXAGGERATION,
    DEEPFILTER_DIR,
    VOICE_REFERENCE,
)

WORKER = Path(__file__).with_name("chatterbox_worker.py")
CLEAN = Path(__file__).with_name("deepfilter_worker.py")


class ChatterboxVoice:
    """Chatterbox (MIT) voice cloned from a reference we own, with dialled-up expressiveness.

    Runs in its own venv (torch) so the studio's venv stays light. Output carries Chatterbox's
    built-in inaudible watermark.
    """

    def __init__(
        self,
        reference: Path = VOICE_REFERENCE,
        exaggeration: float = CHATTERBOX_EXAGGERATION,
        cfg_weight: float = CHATTERBOX_CFG,
    ) -> None:
        self.reference, self.exaggeration, self.cfg_weight = reference, exaggeration, cfg_weight

    def synthesize(self, text: str, out: Path, seed: int = 7) -> None:
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        cmd = [
            str(CHATTERBOX_DIR / ".venv" / "bin" / "python"), str(WORKER),
            f.name, str(self.reference), str(out), str(self.exaggeration), str(self.cfg_weight), str(seed),
        ]  # fmt: skip
        result = subprocess.run(cmd, capture_output=True, text=True)
        Path(f.name).unlink(missing_ok=True)
        if result.returncode != 0 or not out.exists():
            raise RuntimeError(f"chatterbox failed: {result.stderr[-800:]}")
        clean = DEEPFILTER_DIR / ".venv" / "bin" / "python"
        if clean.exists():  # the clone copies the reference room's echo: take it out, timings unchanged
            raw = out.with_name(out.stem + "-echo.wav")
            out.replace(raw)
            subprocess.run([str(clean), str(CLEAN), str(raw), str(out)], capture_output=True, check=True)
