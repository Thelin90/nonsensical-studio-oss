"""Render the Short from its timeline."""

from nonsensical_studio.application.render.plan_timeline import plan_timeline
from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.render.media_probe import MediaProbe
from nonsensical_studio.ports.render.video_renderer import VideoRenderer


def render_video(repo: ProjectRepository, probe: MediaProbe, renderer: VideoRenderer, animated: bool = False) -> None:
    """short.mp4 from stills; with `animated`, short-animated.mp4 using clips/NN.mp4 where they exist."""
    timeline = plan_timeline(repo, probe, animated)
    out = repo.animated_video_path() if animated else repo.video_path()
    renderer.render(timeline, repo.work_dir(), out)
