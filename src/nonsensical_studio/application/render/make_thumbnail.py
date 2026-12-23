"""Make a project's thumbnail."""

from nonsensical_studio.ports import ProjectRepository, ThumbnailRenderer


def make_thumbnail(repo: ProjectRepository, thumbs: ThumbnailRenderer, lines: list[str] | None = None) -> None:
    """Thumbnail from the hook shot; defaults to the hook title lines."""
    text = lines or repo.load_script().hook_lines
    thumbs(repo.shot_path(1), text, repo.thumbnail_path())
