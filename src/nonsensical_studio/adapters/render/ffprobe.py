"""Media durations and frame counts from ffprobe."""

import subprocess
from pathlib import Path


def _probe(media: Path | str, *args: str) -> str:
    cmd = ["ffprobe", "-v", "error", *args, "-of", "csv=p=0", str(media)]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def duration(media: Path | str) -> float:
    return float(_probe(media, "-show_entries", "format=duration"))


def frames(media: Path | str) -> int:
    return int(_probe(media, "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets"))
