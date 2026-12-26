"""Metric scores for an animated take, measured by clip_score_worker.py."""

from pathlib import Path

from nonsensical_studio.adapters.project.worker import run_worker
from nonsensical_studio.models.animation.clip_score import ClipScore

WORKER = Path(__file__).with_name("clip_score_worker.py")


class WorkerClipScorer:
    """CLIP + LAION aesthetic + OpenCV checks; `subject` is tracked, `reference` (refs/subject.png) sets identity."""

    def __init__(self, subject: str | None = None, reference: Path | None = None) -> None:
        self.subject, self.reference = subject, reference

    def score(self, clip: Path, source: Path) -> ClipScore:
        from nonsensical_studio.models.animation.contracts import ClipScoreLine

        extra = [self.subject, *([str(self.reference)] if self.reference else [])] if self.subject else []
        return ClipScore(**run_worker(WORKER, [str(clip), str(source), *extra], f"scoring failed for {clip.name}",
                                      ClipScoreLine))  # fmt: skip
