from nonsensical_studio.domain.stills.style import off_look, strategy

LOOKS = [(99.7, 51.4, 0.069), (88.8, 40.0, 0.062)]


def test_a_still_is_off_the_look_when_oversaturated_or_heavily_outlined() -> None:
    assert off_look((95.0, 45.0, 0.05), LOOKS) == ""  # fewer lines than the look are fine
    assert "saturation 145" in off_look((145.4, 45.0, 0.06), LOOKS)
    assert "lines 0.101" in off_look((105.7, 45.0, 0.101), LOOKS)


def test_the_ladder_goes_from_colours_to_a_redraw_then_ends() -> None:
    assert [strategy(n) for n in range(4)] == ["match", "redraw", "redraw", ""]
