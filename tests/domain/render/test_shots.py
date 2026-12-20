import pytest

from nonsensical_studio.domain.render.shots import END_PADDING, plan_shots, reorder_map
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.script.word import Word


def test_plan_shots_bounds_follow_sentences(narration: str, words: list[Word]) -> None:
    shots = plan_shots(["a.png", "b.png", "c.png"], split_sentences(narration), words, audio_duration=6.0)
    assert [s.start for s in shots] == [0.0, words[5].start, words[9].start]
    assert shots[-1].end == pytest.approx(6.0 + END_PADDING)
    assert all(a.end == b.start for a, b in zip(shots, shots[1:], strict=False))


def test_plan_shots_rejects_count_mismatch(narration: str, words: list[Word]) -> None:
    with pytest.raises(ValueError):
        plan_shots(["a.png"], split_sentences(narration), words, 6.0)


def test_reorder_puts_the_payoff_first_and_drops_a_shot() -> None:
    m = reorder_map([3, 1, 2, 5, 6, 7, 8, 9, 10], 10)
    assert m[1] == 3 and m[2] == 1 and m[4] == 5 and m[9] == 10 and len(m) == 9


def test_reorder_rejects_repeats_and_unknown_shots() -> None:
    with pytest.raises(ValueError):
        reorder_map([1, 1], 10)
    with pytest.raises(ValueError):
        reorder_map([11], 10)
