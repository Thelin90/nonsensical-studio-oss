"""Decide when every shot, caption and title appears."""

from dataclasses import replace

from nonsensical_studio.domain.render.captions import plan_captions
from nonsensical_studio.domain.render.hook import plan_hook
from nonsensical_studio.domain.render.shots import plan_shots
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.render.timeline import Timeline
from nonsensical_studio.ports.project.project_repository import ProjectRepository
from nonsensical_studio.ports.render.media_probe import MediaProbe


def plan_timeline(repo: ProjectRepository, probe: MediaProbe, animated: bool = False) -> Timeline:
    """Decide when each picture, caption and the hook title appear, from the spoken words."""
    script = repo.load_script()
    words = repo.load_words()
    sentences = split_sentences(script.narration)
    images = [str(repo.shot_path(i)) for i in range(1, len(script.prompts) + 1)]
    shots = plan_shots(images, sentences, words, probe.duration(repo.voice_path()))
    if animated:
        clips = [repo.clip_path(i) for i in range(1, len(shots) + 1)]
        shots = [replace(s, clip=str(c)) if c.exists() else s for s, c in zip(shots, clips, strict=True)]
    end = shots[-1].end
    hook = plan_hook(script.hook_lines, sentences, words)
    captions = plan_captions(words, repo.caption_fixes(), end, hook)
    music = repo.music_path()
    timeline = Timeline(shots, captions, hook, str(repo.voice_path()), end, str(music) if music.exists() else None)
    repo.save_timeline(timeline)
    return timeline
