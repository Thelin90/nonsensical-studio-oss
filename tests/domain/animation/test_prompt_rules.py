from nonsensical_studio.domain.animation.prompt_rules import lint


def test_prompt_lint_flags_the_prompts_that_failed_on_mike() -> None:
    shot5 = "the white feathered figure stands upright in the wooden crate on the porch at night"
    shot8 = "the white feathered figure beside him stays exactly the same shape and size"
    shot18 = "the festival crowd cheers and moves through the street"
    assert [c for c, _ in lint(shot5)] == ["shape_change"]
    assert [c for c, _ in lint(shot8)] == ["frozen"]
    assert [c for c, _ in lint(shot18)] == ["limb_loss"]
    assert lint("a chicken pecks", headless=True)[0][0] == "head_regrowth" and lint("a chicken pecks") == []
    assert lint("dust drifts through a warm sunbeam, slow camera push-in") == []


def test_wind_words_are_flagged() -> None:
    assert "chaos" in [c for c, _ in lint("A strong gust of wind sweeps across the farmyard")]
    assert not [c for c, _ in lint("it scratches the ground with one foot") if c == "chaos"]
