from nonsensical_studio.domain.render.captions import plan_captions
from nonsensical_studio.models.render.hook import Hook
from nonsensical_studio.models.script.word import Word
from tests.fakes import words_from


def test_captions_chunk_and_apply_fixes() -> None:
    caps = plan_captions(words_from("twelve years casualty, the pig."), {"casualty,": "casualty?"}, 10.0, None)
    assert [c.text for c in caps] == ["TWELVE YEARS CASUALTY?", "THE PIG."]
    assert caps[0].end <= caps[1].start


def test_captions_hidden_while_hook_shows(words: list[Word]) -> None:
    caps = plan_captions(words, {}, 10.0, Hook(["X"], until=words[5].start))
    assert caps[0].text.startswith("THE EMUS")
