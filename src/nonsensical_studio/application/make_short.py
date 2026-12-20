"""The whole pipeline: voice, stills, video and thumbnail in one call."""

from nonsensical_studio.application.audio.generate_voice import generate_voice
from nonsensical_studio.application.render.make_thumbnail import make_thumbnail
from nonsensical_studio.application.render.render_video import render_video
from nonsensical_studio.application.stills.generate_shots import generate_shots
from nonsensical_studio.ports.audio.transcriber import Transcriber
from nonsensical_studio.ports.audio.voice_synthesizer import VoiceSynthesizer
from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.render.media_probe import MediaProbe
from nonsensical_studio.ports.render.thumbnail_renderer import ThumbnailRenderer
from nonsensical_studio.ports.render.video_renderer import VideoRenderer
from nonsensical_studio.ports.stills.image_generator import ImageGenerator


def make_short(
    repo: ProjectRepository,
    voice: VoiceSynthesizer,
    transcriber: Transcriber,
    images: ImageGenerator,
    probe: MediaProbe,
    renderer: VideoRenderer,
    thumbs: ThumbnailRenderer,
) -> None:
    """Whole pipeline. Stops before upload: the result waits in the project folder for review."""
    generate_voice(repo, voice, transcriber)
    generate_shots(repo, images)
    render_video(repo, probe, renderer)
    make_thumbnail(repo, thumbs)
