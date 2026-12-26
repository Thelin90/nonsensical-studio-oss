"""Blend an edited still back into its original, keeping the original scene (edit_mask_worker.py finds the subject)."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from nonsensical_studio.adapters.project.worker import run_worker
from nonsensical_studio.domain.stills.edit_blend import blend, edit_region, sharpness

WORKER = Path(__file__).with_name("edit_mask_worker.py")
GROW, FEATHER = 15, 8  # px: cover the subject's outline, then fade into the original


def blend_edit(subject: str, original: Path, edited: Path) -> float:
    """Rewrite `edited` as the original with only the subject and its changes from the edit; returns that share."""
    masks = edited.with_name(f"{edited.stem}-mask.npz")
    run_worker(WORKER, [subject, str(original), str(edited), str(masks)], f"edit mask failed for {edited.name}")
    m = np.load(masks)
    region = edit_region(m["subject_before"], m["subject_after"], m["box_before"], m["changed"])
    masks.unlink()
    soft = Image.fromarray(region.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * GROW + 1))
    alpha = np.asarray(soft.filter(ImageFilter.GaussianBlur(FEATHER)), np.float32) / 255
    before, after = Image.open(original).convert("RGB"), Image.open(edited).convert("RGB")
    if after.size != before.size:
        after = after.resize(before.size, Image.Resampling.LANCZOS)
    Image.fromarray(blend(np.asarray(before), np.asarray(after), alpha)).save(edited)
    return round(float(alpha.mean()), 3)


def still_sharpness(path: Path) -> float:
    return sharpness(np.asarray(Image.open(path).convert("L")))


def remove_marks(still: Path, kept: Path) -> int:
    """Paint out stray signatures and watermarks near the still's edges; the marked still is kept at `kept`."""
    clean = still.with_name(f"{still.stem}-clean.png")
    found = run_worker(Path(__file__).with_name("marks_worker.py"), [str(still), str(clean)], f"marks: {still.name}")
    if found["removed"]:
        still.replace(kept)
        clean.replace(still)
    return len(found["removed"])
