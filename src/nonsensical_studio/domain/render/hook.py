"""When the opening title shows."""

from nonsensical_studio.domain.script.sentences import sentence_starts
from nonsensical_studio.models.render.hook import Hook
from nonsensical_studio.models.script.word import Word

HOOK_TAIL = 0.5  # the hook title stays this long after the first sentence ends


def plan_hook(lines: list[str], sentences: list[str], words: list[Word]) -> Hook | None:
    if not lines:
        return None
    idx = sentence_starts(sentences, words)
    first_end = words[idx[1] - 1].end if len(idx) > 1 else words[-1].end
    return Hook(lines, round(first_end + HOOK_TAIL, 2))
