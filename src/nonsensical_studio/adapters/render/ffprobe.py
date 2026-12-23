"""Media durations from ffprobe."""

import subprocess
from pathlib import Path


def duration(media: Path | str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return float(out.strip())
