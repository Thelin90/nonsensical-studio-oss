"""The pose bank: the approved main character painted into new poses, so a still is compared with one in its pose."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.domain.project.contract import checked
from nonsensical_studio.domain.stills.subject import pose_accepted, pose_text
from nonsensical_studio.models.stills.contracts import PoseLine
from nonsensical_studio.ports import ImageEditor

SEEDS = 3
PICTURES = {".png", ".jpg", ".jpeg", ".webp"}


def real_pictures(root: Path) -> list[Path]:
    """The real pictures of the subject in refs/real/, the pose sources."""
    return sorted(p for p in (root / "refs" / "real").glob("*") if p.suffix.lower() in PICTURES)


def pose_anchors(root: Path) -> list[Path]:
    """The accepted pose pictures of the last bank, which join the subject shots."""
    log = root / "refs" / "poses.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    return [p for r in checked(rows, PoseLine, str(log)) if r["accepted"] and (p := root / r["pose"]).exists()]


def stale(root: Path, inputs: list[Path]) -> bool:
    """No bank yet, or an input changed after it."""
    log = root / "refs" / "poses.jsonl"
    return not log.exists() or any(p.exists() and p.stat().st_mtime >= log.stat().st_mtime for p in inputs)


def pose_bank(
    root: Path,
    editor: ImageEditor,
    crop: Path,
    must: list[str],
    likeness: Callable[[Path], float | None],
    others: list[float],
    faults: Callable[[Path], list[str]],
    near: Callable[[Path], list[float]],
    poses: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Paint the subject crop into each real picture's pose (or each pose word without pictures) -> refs/pose-*.png,
    best of SEEDS, every try in refs/poses.jsonl. A try joins the subject shots only by pose_accepted. near: the
    labelled other individuals' likeness to a pose picture."""
    sources: list[Path | str] = [*real_pictures(root)] or [*poses]
    rows, refs = [], tuple[Path, ...]()
    for source in sources:  # a real picture is image 1 and the crop image 2, pose words draw from the crop alone
        if isinstance(source, Path):
            name, stem, image, refs, text = f"refs/real/{source.name}", source.stem, source, (crop,), pose_text(must)
        else:
            stem = re.sub(r"[^a-z0-9]+", "-", source.lower()).strip("-")
            name, image, refs, text = source, crop, (), pose_text(must, source)
        row: dict[str, Any] = {"source": name, "pose": f"refs/pose-{stem}.png", "bar": max(others, default=None)}
        if not others:  # no bar, so nothing could be accepted and no edit is spent
            rows.append(row | {"pose": None, "accepted": False, "why": pose_accepted(None, others, [], [])})
            continue
        for seed in range(1, SEEDS + 1):
            editor.edit(image, text, seed, out := root / row["pose"], refs)
            closest = near(out) if (score := likeness(out)) is not None else []
            why = pose_accepted(score, others, faults(out), closest)
            rows.append(row | {"seed": seed, "likeness": score, "near": max(closest, default=None), "accepted": not why,
                               "why": why})  # fmt: skip
            if not why:
                break
    log = root / "refs" / "poses.jsonl"
    log.write_text("".join(json.dumps(r) + "\n" for r in checked(rows, PoseLine, str(log))))
    return rows
