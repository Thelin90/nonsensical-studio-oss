"""Split the narration into lines and find where each one is spoken."""

import re

from nonsensical_studio.domain.script.numbers import speak_years
from nonsensical_studio.domain.script.text import norm
from nonsensical_studio.models.script.word import Word


def split_sentences(narration: str) -> list[str]:
    """The narration's beats, one per picture.

    If the narration has several lines, each line is one beat (so two short sentences can share
    a picture). A single paragraph is split into sentences.
    """
    lines = [line.strip() for line in narration.strip().splitlines() if line.strip()]
    if len(lines) > 1:
        return lines
    return [s for s in re.split(r"(?<=[.?!])\s+(?=[A-Z])", narration.strip()) if s]


def spoken_text(narration: str) -> str:
    """Narration as one paragraph for the voice, whatever the line layout; years spoken as words."""
    return speak_years(" ".join(narration.split()))


def sentence_starts(sentences: list[str], words: list[Word]) -> list[int]:
    """Index into `words` where each sentence begins, matching its first two words in order.

    Whisper sometimes mishears a short first word ("An officer" -> "and officer"): then the
    sentence is found by its second and third words, and starts one word earlier.
    """
    starts: list[int] = []
    i = 0
    for sentence in sentences:
        parts = [norm(t) for t in sentence.split()]

        def find(tokens: list[str], frm: int) -> int:
            j = frm
            while j < len(words) and not all(
                j + o < len(words) and norm(words[j + o].text) == t for o, t in enumerate(tokens)
            ):
                j += 1
            return j

        j = find(parts[:2], i)
        if j >= len(words) and len(parts) >= 3:
            k = find(parts[1:3], i + 1)
            j = k - 1 if k < len(words) else k
        if j >= len(words):
            raise ValueError(f"could not find the start of sentence: {sentence!r}")
        starts.append(j)
        i = j + 1
    return starts
