"""Targeted edits to a still with Qwen-Image-Edit."""

import re
from pathlib import Path

from nonsensical_studio.adapters.llm.llm import TIMING
from nonsensical_studio.adapters.llm.trace import traced
from nonsensical_studio.adapters.project.worker import make
from nonsensical_studio.config import QWEN_EDIT_MODEL, QWEN_LIGHTNING, VENV_BIN

BAR = re.compile(r"\d+/\d+ \[(\d+):(\d+)<")  # mflux's progress bar: elapsed mm:ss


class QwenImageEdit:
    """Qwen-Image-Edit-2511 (Apache 2.0) via mflux; the Lightning LoRA (Apache 2.0) for 4/8 steps, 20 without it.
    2511 swapped an animal in from a second picture at 0.60 likeness with a clean scene, where 2509 gave 0.33 and
    colour noise."""

    def __init__(self, steps: int = 8, quantize: int = 4, model: str = QWEN_EDIT_MODEL) -> None:
        self.steps, self.quantize, self.model = steps, quantize, model

    def edit(self, image: Path, instruction: str, seed: int, out: Path, references: tuple[Path, ...] = ()) -> None:
        """references: extra pictures the instruction can point to ("the animal from the second picture")."""
        out.parent.mkdir(parents=True, exist_ok=True)
        out.unlink(missing_ok=True)  # mflux never overwrites: it would write NN-edited_1.png and we'd copy the old one
        cmd = [str(VENV_BIN / "mflux-generate-qwen-edit"), "--model", self.model, "-q", str(self.quantize),
               "--steps", str(self.steps),
               "--seed", str(seed), "--image-paths", str(image), *map(str, references), "--prompt", instruction,
               "--output", str(out)]  # fmt: skip
        if self.steps in QWEN_LIGHTNING:
            cmd += ["--guidance", "1.0", "--lora-paths", str(QWEN_LIGHTNING[self.steps]), "--no-bake-lora"]
            # baking merges the LoRA at full precision: peaks at ~51 GB and swaps on a 24 GB Mac
        traced("image_edit", f"{self.model}:q{self.quantize}", instruction, [image, *references], lambda: run(cmd, out))


def run(cmd: list[str], out: Path) -> str:
    """The edit; denoising seconds from mflux's progress bar go to the trace, the rest is loading and saving."""
    stderr = make(cmd, out, "qwen-edit", f"image edit failed for {out.name}")
    TIMING.clear()
    if bars := BAR.findall(stderr):
        TIMING["denoise"] = int(bars[-1][0]) * 60 + int(bars[-1][1])
    return out.name
