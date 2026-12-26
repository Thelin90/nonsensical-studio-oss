"""The folder publish target: copies an approved Short, its thumbnail and upload.md to exports/<topic>/, with a
preview GIF of its first seconds (the README's example comes from the latest one)."""

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from nonsensical_studio.adapters.project.fs_project import FsProject


def preview_gif(video: Path, out: Path, seconds: int = 10) -> None:
    """The first seconds at 240 px wide, 10 fps, one palette for the whole GIF."""
    scale = (
        "fps=10,scale=240:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];"
        "[b][p]paletteuse=dither=bayer:diff_mode=rectangle"
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", str(seconds), "-i", str(video), "-filter_complex", scale,
                    str(out)], check=True)  # fmt: skip


def publish_to_folder(project: Path, exports: Path, preview: Callable[[Path, Path], None] | None = None) -> str:
    """Idempotent: a re-run copies the same files again. The animated Short wins over the stills draft."""
    repo = FsProject(project)
    video = next((v for v in (repo.animated_video_path(), repo.video_path()) if v.exists()), None)
    if video is None:
        raise FileNotFoundError(f"no Short in {project}: render it first")
    (out := exports / project.name).mkdir(parents=True, exist_ok=True)
    for path in (video, repo.thumbnail_path(), project / "upload.md"):
        if path.exists():
            shutil.copy2(path, out / path.name)
    if preview:
        preview(video, out / "preview.gif")
    return f"exported to {out}"
