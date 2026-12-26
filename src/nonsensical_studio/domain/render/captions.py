"""Split the spoken words into captions."""

from nonsensical_studio.domain.script.numbers import merge_split_numbers
from nonsensical_studio.models.render.caption import Caption
from nonsensical_studio.models.render.hook import Hook
from nonsensical_studio.models.script.word import Word

CAPTION_TAIL = 0.6  # a caption lingers this long after its last word
MAX_WORDS = 3
CAPTION_GAP = 0.05  # seconds between two captions: more than a frame at 24 fps, kept after 2-decimal rounding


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
    return separate_captions(captions)


def separate_captions(captions: list[Caption], gap: float = CAPTION_GAP) -> list[Caption]:
    """One caption at a time: in start order, each ends `gap` seconds before the next starts.

    Word timings from speech-to-text can step backwards, which left an earlier caption on screen under a later one."""
    ordered = sorted(captions, key=lambda c: c.start)
    out = []
    for i, c in enumerate(ordered):
        end = min(c.end, ordered[i + 1].start - gap) if i + 1 < len(ordered) else c.end
        if end - c.start >= gap:
            out.append(Caption(c.text, c.start, end))
    return out


def caption_overlaps(captions: list[Caption]) -> list[tuple[str, str]]:
    """Pairs of captions on screen together, at the 2-decimal times the renderer draws them."""
    windows = sorted((round(c.start, 2), round(c.end, 2), c.text) for c in captions)
    return [(a[2], b[2]) for i, a in enumerate(windows) for b in windows[i + 1 :] if b[0] < a[1] and b[0] < b[1]]
