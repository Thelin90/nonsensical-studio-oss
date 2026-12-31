"""Subject likeness between stills, measured by still_identity_worker.py."""

from pathlib import Path

from nonsensical_studio.adapters.project.worker import run_worker

WORKER = Path(__file__).with_name("still_identity_worker.py")


def still_identity(
    subject: str, reference: Path | list[Path], stills: list[Path], crop: Path | None = None
) -> dict[Path, float | None]:
    """OWLv2 crop + DINOv2 cosine of each still's subject to the closest reference, in the video-gen venv, with the
    models loaded once for all references. crop: also save the first reference's subject crop there."""
    from nonsensical_studio.models.stills.contracts import IdentityLine

    refs = reference if isinstance(reference, list) else [reference]
    args = [*(["--crop", str(crop)] if crop else []), "--references", str(len(refs)), subject, *map(str, refs + stills)]
    line = run_worker(WORKER, args, "still identity failed", IdentityLine, nice=True)
    return {Path(k): v for k, v in line["identity"].items()}
