"""Make the background music for a project."""

from nonsensical_studio.ports.audio.music_generator import MusicGenerator
from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.render.media_probe import MediaProbe

TAIL = 2.0  # a little longer than the narration so the bed never runs out before the video ends


def generate_music(
    repo: ProjectRepository, music: MusicGenerator, probe: MediaProbe, style: str, seed: int = 1
) -> None:
    """Make a background bed as long as the narration (plus a tail) for this project."""
    out = repo.music_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    music.generate(style, probe.duration(repo.voice_path()) + TAIL, seed, out)
