"""Metric scores for an animated take, measured by clip_score_worker.py."""

from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.project.worker import run_worker
from nonsensical_studio.models.animation.clip_score import ClipScore

WORKER = Path(__file__).with_name("clip_score_worker.py")
PEOPLE_WORKER = Path(__file__).with_name("people_worker.py")


class WorkerClipScorer:
    """CLIP + LAION aesthetic + OpenCV checks; `subject` is tracked, `reference` (refs/subject.png) sets identity,
    `part` (a body part the subject is missing) turns on the check that it grows back."""

    def __init__(self, subject: str | None = None, reference: Path | None = None, part: str = "") -> None:
        self.subject, self.reference, self.part = subject, reference, part

    def score(self, clip: Path, source: Path) -> ClipScore:
        from nonsensical_studio.models.animation.contracts import ClipScoreLine

        extra = [self.subject, *([str(self.reference)] if self.reference else [])] if self.subject else []
        extra += [f"--part={self.part}"] if self.part else []
        return ClipScore(**run_worker(WORKER, [str(clip), str(source), *extra], f"scoring failed for {clip.name}",
                                      ClipScoreLine))  # fmt: skip


def detect_people(clip: Path, still: Path) -> dict[str, Any]:
    """OWLv2 boxes of config.PEOPLE_QUERIES in the still and in sampled frames of the take."""
    from nonsensical_studio.config import PEOPLE_FRAMES, PEOPLE_QUERIES
    from nonsensical_studio.models.animation.contracts import PeopleLine

    args = [str(clip), str(still), str(PEOPLE_FRAMES), *PEOPLE_QUERIES]
    return run_worker(PEOPLE_WORKER, args, f"people check failed for {clip.name}", PeopleLine)
