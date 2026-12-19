"""Make a project's thumbnail."""

from ports.project.project_repository import ProjectRepository
from ports.render.thumbnail_renderer import ThumbnailRenderer


def make_thumbnail(repo: ProjectRepository, thumbs: ThumbnailRenderer, lines: list[str] | None = None) -> None:
    """Thumbnail from the hook shot; defaults to the hook title lines."""
    text = lines or repo.load_script().hook_lines
    thumbs.render(repo.shot_path(1), text, repo.thumbnail_path())
