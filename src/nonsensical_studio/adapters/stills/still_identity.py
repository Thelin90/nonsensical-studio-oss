"""Subject likeness between stills, measured by still_identity_worker.py."""

import json
import subprocess
from pathlib import Path

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env

WORKER = Path(__file__).with_name("still_identity_worker.py")


def still_identity(subject: str, reference: Path, stills: list[Path]) -> dict[Path, float | None]:
    """OWLv2 crop + DINOv2 cosine of each still's subject to the reference still's, in the video-gen venv."""
    python = VIDEO_GEN_DIR / ".venv" / "bin" / "python"
    args = ["nice", "-n", "19", str(python), str(WORKER), subject, str(reference), *map(str, stills)]
    result = subprocess.run(args, env=tool_env(), capture_output=True, text=True)
    lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
    if result.returncode != 0 or not lines:
        raise RuntimeError(f"still identity failed: {result.stderr[-800:]}")
    from nonsensical_studio.domain.project.contract import checked_one
    from nonsensical_studio.models.stills.contracts import IdentityLine

    line = checked_one(json.loads(lines[-1]), IdentityLine, WORKER.name)
    return {Path(k): v for k, v in line["identity"].items()}
