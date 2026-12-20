"""Split the spoken words into captions."""

from nonsensical_studio.domain.script.numbers import merge_split_numbers
from nonsensical_studio.models.render.caption import Caption
from nonsensical_studio.models.render.hook import Hook
from nonsensical_studio.models.script.word import Word

CAPTION_TAIL = 0.6  # a caption lingers this long after its last word
MAX_WORDS = 3


def plan_captions(words: list[Word], fixes: dict[str, str], end: float, hook: Hook | None) -> list[Caption]:
    """Up to three words per caption, breaking after punctuation; hidden while the hook title shows."""
    fixed = [Word(fixes.get(w.text, w.text), w.start, w.end) for w in merge_split_numbers(words)]
    chunks: list[list[Word]] = [[]]
    for w in fixed:
        chunks[-1].append(w)
        if len(chunks[-1]) == MAX_WORDS or w.text[-1] in ".,?!":
            chunks.append([])
    chunks = [c for c in chunks if c]
    if hook:
        chunks = [c for c in chunks if c[0].start >= hook.until - 0.05]
    captions = []
    for i, c in enumerate(chunks):
        nxt = chunks[i + 1][0].start if i + 1 < len(chunks) else end
        captions.append(Caption(" ".join(w.text for w in c).upper(), c[0].start, min(nxt, c[-1].end + CAPTION_TAIL)))
    return captions
