"""Text to still picture with FLUX on the Mac GPU."""

import subprocess
from pathlib import Path

from nonsensical_studio.config import STYLE, VENV_BIN, tool_env


class FluxSchnell:
    """FLUX.1 schnell (Apache 2.0) on the Mac GPU via mflux. -q 4 fits in 24 GB without swapping."""

    def __init__(self, width: int = 768, height: int = 1344, quantize: int = 4, steps: int = 4) -> None:
        self.width, self.height, self.quantize, self.steps = width, height, quantize, steps

    def generate(self, prompt: str, seed: int, out: Path) -> None:
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(VENV_BIN / "mflux-generate"),
            "--model", "schnell",
            "-q", str(self.quantize),
            "--steps", str(self.steps),
            "--seed", str(seed),
            "--width", str(self.width),
            "--height", str(self.height),
            "--output", str(out),
            "--prompt", f"{STYLE} {prompt}",
        ]  # fmt: skip
        result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True)
        if result.returncode != 0 or not out.exists():
            raise RuntimeError(f"image generation failed for {out.name}: {result.stderr[-800:]}")
