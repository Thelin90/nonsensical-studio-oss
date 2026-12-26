import pytest

from nonsensical_studio.domain.render.hook import plan_hook
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.script.word import Word


def test_hook_lasts_until_first_sentence_ends(narration: str, words: list[Word]) -> None:
    hook = plan_hook(["TOWN VS", "GEESE?"], split_sentences(narration), words)
    assert hook is not None
    assert hook.until == pytest.approx(words[4].end + 0.5)
    assert plan_hook([], split_sentences(narration), words) is None
