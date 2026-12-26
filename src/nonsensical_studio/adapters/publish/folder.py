"""The folder publish target: copies an approved Short, its thumbnail and upload.md to exports/<topic>/."""

import shutil
from pathlib import Path

from nonsensical_studio.adapters.project.fs_project import FsProject


def publish_to_folder(project: Path, exports: Path) -> str:
    """Idempotent: a re-run copies the same files again. The animated Short wins over the stills draft."""
    repo = FsProject(project)
    video = next((v for v in (repo.animated_video_path(), repo.video_path()) if v.exists()), None)
    if video is None:
        raise FileNotFoundError(f"no Short in {project}: render it first")
    (out := exports / project.name).mkdir(parents=True, exist_ok=True)
    for path in (video, repo.thumbnail_path(), project / "upload.md"):
        if path.exists():
            shutil.copy2(path, out / path.name)
    return f"exported to {out}"
