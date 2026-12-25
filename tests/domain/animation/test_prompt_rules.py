from nonsensical_studio.domain.animation.prompt_rules import drop_avoided, drop_risky_clauses, lint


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


def test_drop_risky_clauses_keeps_the_action_and_drops_the_wind() -> None:
    prompt = "Pershing lowers the medal to the dog while his gaze stays fixed, and a flag ripples in the breeze."
    assert drop_risky_clauses(prompt) == "Pershing lowers the medal to the dog while his gaze stays fixed."
    assert drop_risky_clauses("A strong wind blows across the field.") == ""


def test_clauses_naming_an_avoided_word_are_dropped():
    prompt = "The dog's head turns slightly right, ears stay folded, stub tail wags once; one soldier shifts weight."
    assert (
        drop_avoided(prompt, ["tail"])
        == "The dog's head turns slightly right, ears stay folded, one soldier shifts weight."
    )
