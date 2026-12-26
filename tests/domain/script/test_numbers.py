from nonsensical_studio.domain.script.numbers import merge_split_numbers, merge_spoken_years, speak_years, year_words
from nonsensical_studio.models.script.word import Word


def test_merge_split_numbers() -> None:
    merged = merge_split_numbers([Word("20", 1.0, 1.2), Word(",000", 1.2, 1.5), Word("geese", 1.6, 1.9)])
    assert [w.text for w in merged] == ["20,000", "geese"]
    assert merged[0].end == 1.5


def test_merge_hyphenated_words() -> None:
    words = [Word("His", 7.5, 7.7), Word("mother", 7.78, 8.14), Word("-in", 8.14, 8.3), Word("-law", 8.3, 8.44)]
    merged = merge_split_numbers(words)
    assert [w.text for w in merged] == ["His", "mother-in-law"]
    assert merged[-1].start == 7.78 and merged[-1].end == 8.44


def test_years_are_spoken_as_words_and_captioned_as_digits() -> None:
    assert year_words(1913) == "nineteen thirteen"
    assert year_words(1905) == "nineteen oh five"
    assert year_words(1900) == "nineteen hundred"
    assert year_words(1928) == "nineteen twenty-eight"
    assert (
        speak_years("In 1913, a cat. It died in 1928.")
        == "In nineteen thirteen, a cat. It died in nineteen twenty-eight."
    )
    words = [Word("In", 0, 0.4), Word("nineteen", 0.4, 0.8), Word("twenty-eight,", 0.8, 1.4), Word("a", 1.5, 1.6)]
    assert [(w.text, w.start, w.end) for w in merge_spoken_years(words)] == [
        ("In", 0, 0.4),
        ("1928,", 0.4, 1.4),
        ("a", 1.5, 1.6),
    ]
    assert [w.text for w in merge_spoken_years([Word("1913,", 0, 1)])] == ["1913,"]
