"""Transcode before storing (docs/data-lake.md, "Storage and codecs"): lossless WebP for approved stills, WebP q90
for the rest, takes as Wan wrote them, the final render as H.264 CRF 23 + AAC 128k."""

import hashlib
import subprocess
from pathlib import Path

from PIL import Image

from nonsensical_studio.adapters.render.ffprobe import frames

WEBP_LOSSY_QUALITY = 90
VIDEO_ARCHIVE = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "slow",
                 "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]  # fmt: skip


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def to_webp(src: Path, dest: Path, lossless: bool) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    quality = {"lossless": True} if lossless else {"quality": WEBP_LOSSY_QUALITY}
    with Image.open(src) as im:
        im.convert("RGB").save(dest, "WEBP", method=6, **quality)
    return dest


def video_archive(src: Path, dest: Path) -> Path:
    """H.264 CRF 23 copy for storage; fails if the frame count changes."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["nice", "ffmpeg", "-loglevel", "error", "-y", "-i", str(src), *VIDEO_ARCHIVE, str(dest)], check=True
    )
    if frames(src) != frames(dest):
        dest.unlink()
        raise ValueError(f"transcode changed the frame count of {src.name}")
    return dest


def ffmpeg_version() -> str:
    return subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True).stdout.split()[2]


class FfmpegPillowCodec:
    """The MediaCodec port: Pillow for images, ffmpeg for video and contact sheets."""

    sha256, to_webp, video_archive = staticmethod(sha256), staticmethod(to_webp), staticmethod(video_archive)
    frame_count = staticmethod(frames)

    def contact_sheet(self, clip: Path, still: Path, folder: Path) -> tuple[Path, Path]:
        from nonsensical_studio.adapters.llm.judges import contact_sheets

        return contact_sheets(clip, still, folder)
