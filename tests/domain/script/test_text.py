from nonsensical_studio.domain.script.text import misheard


def test_misheard_finds_slurred_words() -> None:
    script = "A German grenade hit him with shrapnel. Still outranking Conroy."
    heard = "A German grenade hit him with a trapknell, still up ranking Conroy."
    assert misheard(script, heard) == ["shrapnel", "outranking"]


def test_misheard_clean_take() -> None:
    assert misheard("In 1917, legend says, one did.", "In 1917 legend says One did") == []
