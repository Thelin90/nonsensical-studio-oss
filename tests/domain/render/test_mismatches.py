from nonsensical_studio.domain.render.mismatches import caption_mismatches
from nonsensical_studio.models.script.word import Word


def test_misheard_names_are_flagged_until_fixed() -> None:
    words = [Word("They", 0, 1), Word("named", 1, 2), Word("him", 2, 3), Word("Wajtek.", 3, 4)]
    assert caption_mismatches(words, "They named him Wojtek.", {}) == ["Wajtek."]
    assert caption_mismatches(words, "They named him Wojtek.", {"Wajtek.": "Wojtek."}) == []
