from nonsensical_studio.domain.animation.prompt_rules import drop_avoided, drop_risky_clauses, lint


def test_prompt_lint_flags_the_prompts_that_failed() -> None:
    shot5 = "the white figure stands upright in the wooden box on the porch at night"
    shot8 = "the white figure beside him stays exactly the same shape and size"
    shot18 = "the festival crowd cheers and moves through the street"
    assert [c for c, _ in lint(shot5)] == ["shape_change"]
    assert [c for c, _ in lint(shot8)] == ["frozen"]
    assert [c for c, _ in lint(shot18)] == ["limb_loss"]
    assert lint("a bird pecks", part="head")[0][0] == "head_regrowth" and lint("a bird pecks") == []
    assert lint("dust drifts through a warm sunbeam, slow camera push-in") == []
    assert lint("one paw lifts, kicking up a small puff of dust")[0][0] == "chaos"
    assert lint("the general pins the medal on his coat")[0][0] == "unnatural_hands"


def test_wind_words_are_flagged() -> None:
    assert "chaos" in [c for c, _ in lint("A strong gust of wind sweeps across the farmyard")]
    assert not [c for c, _ in lint("it scratches the ground with one foot") if c == "chaos"]


def test_drop_risky_clauses_keeps_the_action_and_drops_the_wind() -> None:
    prompt = "A person hands the prop to the animal while their gaze stays fixed, and a flag ripples in the breeze."
    assert drop_risky_clauses(prompt) == "A person hands the prop to the animal while their gaze stays fixed."
    assert drop_risky_clauses("A strong wind blows across the field.") == ""


def test_clauses_naming_an_avoided_word_are_dropped():
    prompt = "The animal's head turns slightly right, ears stay folded, short tail wags once; one person shifts weight."
    assert (
        drop_avoided(prompt, ["tail"])
        == "The animal's head turns slightly right, ears stay folded, one person shifts weight."
    )


def test_the_missing_part_is_read_from_the_judge_notes() -> None:
    from nonsensical_studio.domain.animation.prompt_rules import missing_part

    assert missing_part("A white bird, missing his head: the neck ends in a stump.") == "head"
    assert missing_part("A dog with four legs and one tail.") == ""
