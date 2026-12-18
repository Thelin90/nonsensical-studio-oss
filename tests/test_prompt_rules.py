def test_wind_words_are_flagged() -> None:
    from domain.prompt_rules import lint

    assert "chaos" in [c for c, _ in lint("A strong gust of wind sweeps across the farmyard")]
    assert not [c for c, _ in lint("it scratches the ground with one foot") if c == "chaos"]
