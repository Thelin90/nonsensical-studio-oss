"""Metric scores for an animated take, measured by clip_score_worker.py."""

import json
import subprocess
from pathlib import Path

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env
from nonsensical_studio.models.animation.clip_score import ClipScore

WORKER = Path(__file__).with_name("clip_score_worker.py")


class WorkerClipScorer:
    """CLIP + LAION aesthetic + OpenCV checks, run in the video-gen venv."""

    def __init__(self, subject: str | None = None) -> None:
        self.subject = subject  # e.g. "a white chicken": tracked through the clip to catch shape changes

    def score(self, clip: Path, source: Path) -> ClipScore:
        python = VIDEO_GEN_DIR / ".venv" / "bin" / "python"
        args = [str(python), str(WORKER), str(clip), str(source), *([self.subject] if self.subject else [])]
        result = subprocess.run(args, env=tool_env(), capture_output=True, text=True)
        lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
        if result.returncode != 0 or not lines:
            raise RuntimeError(f"scoring failed for {clip.name}: {result.stderr[-800:]}")
        return ClipScore(**json.loads(lines[-1]))
