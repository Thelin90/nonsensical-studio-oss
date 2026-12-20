"""Transcode before storing (docs/data-lake.md, "Storage and codecs").

- approved or picked stills: lossless WebP (68% of the PNG, identical pixels)
- unpicked tries, contact sheets, frames: WebP quality 90 (10-14% of the PNG; Claude's Read tool accepts WebP)
- take videos: stored as Wan wrote them (already H.264); re-encoding would change the checksum labels point to
- final render archive: H.264 High CRF 23 + AAC 128k, +faststart (the upload master stays local)
"""

import hashlib
import subprocess
from pathlib import Path

from PIL import Image

WEBP_LOSSY_QUALITY = 90
VIDEO_ARCHIVE = [
    "-c:v",
    "libx264",
    "-profile:v",
    "high",
    "-pix_fmt",
    "yuv420p",
    "-crf",
    "23",
    "-preset",
    "slow",
    "-c:a",
    "aac",
    "-b:a",
    "128k",
    "-movflags",
    "+faststart",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pixel_sha256(path: Path) -> str:
    """Identity of an image by its decoded pixels, so a lossless re-encode keeps the same id."""
    with Image.open(path) as im:
        return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()


def to_webp(src: Path, dest: Path, lossless: bool) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgb = im.convert("RGB")
        if lossless:
            rgb.save(dest, "WEBP", lossless=True, method=6)
        else:
            rgb.save(dest, "WEBP", quality=WEBP_LOSSY_QUALITY, method=6)
    return dest


def video_archive(src: Path, dest: Path) -> Path:
    """H.264 CRF 23 copy for storage; fails if the frame count changes."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["nice", "ffmpeg", "-loglevel", "error", "-y", "-i", str(src), *VIDEO_ARCHIVE, str(dest)], check=True
    )
    if _frames(src) != _frames(dest):
        dest.unlink()
        raise ValueError(f"transcode changed the frame count of {src.name}")
    return dest


def _frames(path: Path) -> int:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_packets",
            "-show_entries",
            "stream=nb_read_packets",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return int(out.strip())


def ffmpeg_version() -> str:
    out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout
    return out.split()[2]


class FfmpegPillowCodec:
    """The MediaCodec port: Pillow for images, ffmpeg for video and contact sheets."""

    def sha256(self, path: Path) -> str:
        return sha256(path)

    def to_webp(self, src: Path, dest: Path, lossless: bool) -> Path:
        return to_webp(src, dest, lossless)

    def video_archive(self, src: Path, dest: Path) -> Path:
        return video_archive(src, dest)

    def frame_count(self, path: Path) -> int:
        return _frames(path)

    def contact_sheet(self, clip: Path, still: Path, folder: Path) -> tuple[Path, Path]:
        from nonsensical_studio.adapters.llm.claude_judge import contact_sheets

        return contact_sheets(clip, still, folder)
