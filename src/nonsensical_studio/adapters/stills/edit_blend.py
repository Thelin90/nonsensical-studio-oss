"""Blend an edited still back into its original, keeping the original scene (edit_mask_worker.py finds the subject)."""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env
from nonsensical_studio.domain.stills.edit_blend import blend, edit_region, sharpness

WORKER = Path(__file__).with_name("edit_mask_worker.py")
GROW, FEATHER = 15, 8  # px: cover the subject's outline, then fade into the original


def blend_edit(subject: str, original: Path, edited: Path) -> float:
    """Rewrite `edited` as the original with only the subject and its changes taken from the edit.

    Returns the share of the picture taken from the edit."""
    masks = edited.with_name(f"{edited.stem}-mask.npz")
    python = VIDEO_GEN_DIR / ".venv" / "bin" / "python"
    args = [str(python), str(WORKER), subject, str(original), str(edited), str(masks)]
    result = subprocess.run(args, env=tool_env(), capture_output=True, text=True)
    if result.returncode != 0 or not masks.exists():
        raise RuntimeError(f"edit mask failed for {edited.name}: {result.stderr[-800:]}")
    m = np.load(masks)
    region = edit_region(m["subject_before"], m["subject_after"], m["box_before"], m["changed"])
    masks.unlink()
    soft = Image.fromarray(region.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * GROW + 1))
    alpha = np.asarray(soft.filter(ImageFilter.GaussianBlur(FEATHER)), np.float32) / 255
    before = Image.open(original).convert("RGB")
    after = Image.open(edited).convert("RGB")
    if after.size != before.size:
        after = after.resize(before.size, Image.Resampling.LANCZOS)
    Image.fromarray(blend(np.asarray(before), np.asarray(after), alpha)).save(edited)
    return round(float(alpha.mean()), 3)


def still_sharpness(path: Path) -> float:
    """Sharpness of a still on its grey values."""
    return sharpness(np.asarray(Image.open(path).convert("L")))
