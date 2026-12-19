"""The whole pipeline: voice, stills, video and thumbnail in one call."""

from application.audio.generate_voice import generate_voice
from application.render.make_thumbnail import make_thumbnail
from application.render.render_video import render_video
from application.stills.generate_shots import generate_shots
from ports.audio.transcriber import Transcriber
from ports.audio.voice_synthesizer import VoiceSynthesizer
from ports.project.project_repository import ProjectRepository
from ports.render.media_probe import MediaProbe
from ports.render.thumbnail_renderer import ThumbnailRenderer
from ports.render.video_renderer import VideoRenderer
from ports.stills.image_generator import ImageGenerator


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
