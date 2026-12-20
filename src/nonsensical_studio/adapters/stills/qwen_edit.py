"""Targeted edits to a still with Qwen-Image-Edit."""

import subprocess
from pathlib import Path

from nonsensical_studio.config import QWEN_LIGHTNING, VENV_BIN, tool_env


class QwenImageEdit:
    """Qwen-Image-Edit-2509 (Apache 2.0) via mflux, with the lightx2v Lightning LoRA (Apache 2.0) for 4/8 steps.

    20 steps without the LoRA is the slow, most faithful setting (~28 min on 24 GB); 8 steps ~5-9 min.
    """

    def __init__(self, steps: int = 8, quantize: int = 4) -> None:
        self.steps, self.quantize = steps, quantize

    def edit(self, image: Path, instruction: str, seed: int, out: Path, references: tuple[Path, ...] = ()) -> None:
        """references: extra pictures the instruction can point to ("the dog from the second picture")."""
        out.parent.mkdir(parents=True, exist_ok=True)
        out.unlink(missing_ok=True)  # mflux never overwrites: it would write NN-edited_1.png and we'd copy the old one
        cmd = [
            str(VENV_BIN / "mflux-generate-qwen-edit"),
            "-q", str(self.quantize),
            "--steps", str(self.steps),
            "--seed", str(seed),
            "--image-paths", str(image), *map(str, references),
            "--prompt", instruction,
            "--output", str(out),
        ]  # fmt: skip
        if self.steps in QWEN_LIGHTNING:
            cmd += ["--guidance", "1.0", "--lora-paths", str(QWEN_LIGHTNING[self.steps]), "--no-bake-lora"]
            # baking merges the LoRA at full precision: peaks at ~51 GB and swaps on a 24 GB Mac
        result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True)
        if result.returncode != 0 or not out.exists():
            raise RuntimeError(f"image edit failed for {image.name}: {result.stderr[-800:]}")
