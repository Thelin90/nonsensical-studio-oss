from nonsensical_studio.domain.render.captions import CAPTION_GAP, caption_overlaps, plan_captions, separate_captions
from nonsensical_studio.models.render.caption import Caption
from nonsensical_studio.models.render.hook import Hook
from nonsensical_studio.models.script.word import Word
from tests.fakes import words_from


def test_captions_chunk_and_apply_fixes() -> None:
    caps = plan_captions(words_from("twelve years casualty, the pig."), {"casualty,": "casualty?"}, 10.0, None)
    assert [c.text for c in caps] == ["TWELVE YEARS CASUALTY?", "THE PIG."]
    assert caps[0].end <= caps[1].start


def test_captions_hidden_while_hook_shows(words: list[Word]) -> None:
    caps = plan_captions(words, {}, 10.0, Hook(["X"], until=words[5].start))
    assert caps[0].text.startswith("THE GEESE")


def test_captions_never_overlap_when_word_timings_step_backwards() -> None:
    # speech-to-text put "the pig." before the end of the previous words: two captions shared the screen
    words = [
        Word("twelve", 1.0, 1.4),
        Word("years.", 1.4, 2.0),
        Word("the", 2.6, 2.8),
        Word("pig.", 2.8, 3.2),
        Word("only", 1.9, 2.3),
        Word("casualty.", 2.3, 2.5),
    ]
    caps = plan_captions(words, {}, 10.0, None)
    assert caption_overlaps(caps) == []
    assert all(a.end + CAPTION_GAP <= b.start + 1e-9 for a, b in zip(caps, caps[1:], strict=False))


def test_separate_captions_orders_cues_and_keeps_a_gap() -> None:
    caps = [Caption("B", 2.0, 3.0), Caption("A", 1.0, 2.5)]
    assert caption_overlaps(caps) == [("A", "B")]
    assert separate_captions(caps) == [Caption("A", 1.0, 2.0 - CAPTION_GAP), Caption("B", 2.0, 3.0)]
