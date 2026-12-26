import pytest

from nonsensical_studio.domain.script.sentences import sentence_starts, split_sentences, spoken_text
from nonsensical_studio.models.script.word import Word


def test_split_sentences(narration: str) -> None:
    assert split_sentences(narration) == ["So the town sent boats.", "The geese scattered fast.", "The geese won."]


def test_one_line_per_picture_lets_sentences_share_a_shot() -> None:
    narration = "So the town sent boats.\nThe geese scattered fast. The geese won."
    assert split_sentences(narration) == ["So the town sent boats.", "The geese scattered fast. The geese won."]
    assert spoken_text(narration) == "So the town sent boats. The geese scattered fast. The geese won."


def test_sentence_start_needs_two_words_not_the_first_the(narration: str, words: list[Word]) -> None:
    # regression: "the" inside "So the town" must not be taken as the start of "The geese scattered"
    starts = sentence_starts(split_sentences(narration), words)
    assert [words[i].text for i in starts] == ["So", "The", "The"]
    assert starts == [0, 5, 9]


def test_missing_sentence_raises(words: list[Word]) -> None:
    with pytest.raises(ValueError):
        sentence_starts(["Nothing like this."], words)


def test_sentence_starts_survives_a_misheard_first_word() -> None:
    heard = ["under", "his", "coat", "and", "officer", "found", "him", "he", "saluted"]
    words = [Word(t, i, i + 0.5) for i, t in enumerate(heard)]
    assert sentence_starts(["Under his coat.", "An officer found him."], words) == [0, 3]
