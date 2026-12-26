"""A still's palette, and a still's colours moved to the look shots' (numpy and Pillow, no model)."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from nonsensical_studio.domain.stills.style import Palette


def _rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def palette(path: Path) -> Palette:
    image = Image.open(path).convert("RGB")
    rgb, sat = np.asarray(image, dtype=np.float32), np.asarray(image.convert("HSV"))[..., 1]
    edges = np.asarray(image.convert("L").filter(ImageFilter.FIND_EDGES)) > 64
    return float(sat.mean()), float(rgb[..., 0].mean() - rgb[..., 2].mean()), float(edges.mean())


def match_palette(path: Path, looks: list[Path], out: Path) -> None:
    """Each colour channel to the look shots' mean and spread, then saturation to their mean."""
    ref = np.concatenate([_rgb(p).reshape(-1, 3) for p in looks])
    rgb = _rgb(path)
    rgb = (rgb - rgb.mean((0, 1))) / (rgb.std((0, 1)) + 1e-6) * ref.std(0) + ref.mean(0)
    hsv = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("HSV"), dtype=np.float32)
    target = np.mean([palette(p)[0] for p in looks])
    hsv[..., 1] = np.clip(hsv[..., 1] * target / max(float(hsv[..., 1].mean()), 1.0), 0, 255)
    Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB").save(out)
