from nonsensical_studio.domain.script.text import misheard


def test_misheard_finds_slurred_words() -> None:
    script = "A stray shell hit him with shrapnel. Still outranking his owner."
    heard = "A stray shell hit him with a trapknell, still up ranking his owner."
    assert misheard(script, heard) == ["shrapnel", "outranking"]


def test_misheard_clean_take() -> None:
    assert misheard("In 1913, legend says, one did.", "In 1913 legend says One did") == []
