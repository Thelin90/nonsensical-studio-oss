from nonsensical_studio.domain.stills.subject import (
    reference_shot,
    subject_edit,
    trait_questions,
    traits_text,
    trusted,
    wrong_traits,
)


def test_traits_become_judge_rules():
    text = traits_text({"must": ["a stub tail", "small ears"], "never": ["a long tail"]})
    assert "must have, in every picture: a stub tail; small ears." in text
    assert "never show: a long tail (wrong_subject, severity 3)" in text


def test_no_traits_no_rules():
    assert traits_text({}) == ""


def test_reference_names_a_shot_or_a_file():
    assert reference_shot("2") == 2
    assert reference_shot("refs/subject.png") == 0


def test_trait_questions_and_the_traits_a_still_gets_wrong():
    traits = {"must": ["a stub tail"], "never": ["large upright bat ears"]}
    assert trait_questions(traits) == {
        "must_0": "Does the main animal have a stub tail?",
        "never_0": "Does the main animal have or show large upright bat ears?",
    }
    assert wrong_traits(traits, {"must_0": False, "never_0": True}) == [
        "missing a stub tail",
        "has large upright bat ears",
    ]
    assert wrong_traits(traits, {"must_0": True, "never_0": False}) == []


def test_only_questions_the_reference_answers_right_are_trusted():
    questions = {"must_0": "stub tail?", "must_1": "slim legs?", "never_0": "long tail?", "never_1": "bat ears?"}
    answers = {"must_0": True, "must_1": False, "never_0": False, "never_1": True}
    assert trusted(questions, answers) == {"must_0": "stub tail?", "never_0": "long tail?"}


def test_a_subject_edit_names_the_traits_and_keeps_the_scene():
    text = subject_edit({"must": ["a stub tail"]}, ["has a long tail"])
    assert "a stub tail" in text and "replace a long tail with a stub tail" in text and "the scene" in text


def test_a_wrong_trait_leads_with_the_matching_must_trait():
    text = subject_edit({"must": ["a stub tail", "small ears folded back"]}, ["has large ears standing straight up"])
    assert text.startswith("Change only this: replace large ears standing straight up with small ears folded back")
