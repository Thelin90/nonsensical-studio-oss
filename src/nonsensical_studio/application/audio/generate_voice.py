"""Make the narration and its word timings."""

import shutil

from nonsensical_studio.domain.script.numbers import merge_spoken_years
from nonsensical_studio.domain.script.sentences import spoken_text
from nonsensical_studio.domain.script.text import misheard
from nonsensical_studio.ports.audio.transcriber import Transcriber
from nonsensical_studio.ports.audio.voice_synthesizer import VoiceSynthesizer
from nonsensical_studio.ports.project.project_repository import ProjectRepository

SEEDS = (7, 8, 9, 10)  # up to 4 takes; Chatterbox is stochastic, a slurred word usually comes out clean on a retry


def generate_voice(repo: ProjectRepository, voice: VoiceSynthesizer, transcriber: Transcriber) -> list[str]:
    """Narrate the script, then record when each word is spoken. Each take is checked by transcribing it: the
    first take whose transcript has every script word wins, else the take with the fewest misheard words.
    Returns the misheard words of the kept take (empty = clean)."""
    script = repo.load_script()
    out = repo.voice_path()
    best: tuple[int, int, list[str], list] | None = None  # (misses, seed, missed words, words)
    for seed in SEEDS:
        take = out.with_name(f"narration-seed{seed}{out.suffix}")
        voice.synthesize(spoken_text(script.narration), take, seed)
        words = merge_spoken_years(transcriber.transcribe(take))
        missed = misheard(script.narration, " ".join(w.text for w in words))
        print(f"voice seed {seed}: {len(missed)} misheard {missed}")
        if best is None or len(missed) < best[0]:
            best = (len(missed), seed, missed, words)
        if not missed:
            break
    assert best is not None
    shutil.copy(out.with_name(f"narration-seed{best[1]}{out.suffix}"), out)
    repo.save_words(best[3])
    return best[2]
