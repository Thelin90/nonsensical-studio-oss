"""Media durations from ffprobe."""

import subprocess
from pathlib import Path


class FfprobeProbe:
    def duration(self, media: Path) -> float:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return float(out.strip())
