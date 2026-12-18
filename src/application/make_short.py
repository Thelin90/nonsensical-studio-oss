from application.generate_shots import generate_shots
from application.generate_voice import generate_voice
from application.make_thumbnail import make_thumbnail
from application.render_video import render_video
from ports.image_generator import ImageGenerator
from ports.media_probe import MediaProbe
from ports.project_repository import ProjectRepository
from ports.thumbnail_renderer import ThumbnailRenderer
from ports.transcriber import Transcriber
from ports.video_renderer import VideoRenderer
from ports.voice_synthesizer import VoiceSynthesizer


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
