from nonsensical_studio.domain.stills.subject import (
    OTHER,
    fit_bar,
    not_anchor,
    positive,
    redraw_text,
    reference_shot,
    subject_edit,
    swap_text,
    trait_questions,
    traits_text,
    trusted,
    wrong_traits,
)


def test_traits_become_judge_rules():
    text = traits_text({"must": ["a short tail", "small ears"], "never": ["a long tail"]})
    assert "must have, in every picture: a short tail; small ears." in text
    assert "never show: a long tail (wrong_subject, severity 3)" in text


def test_no_traits_no_rules():
    assert traits_text({}) == ""


def test_reference_names_a_shot_or_a_file():
    assert reference_shot("2") == 2
    assert reference_shot("refs/subject.png") == 0


def test_trait_questions_and_the_traits_a_still_gets_wrong():
    traits = {"must": ["a short tail"], "never": ["large upright bat ears"]}
    assert trait_questions(traits) == {
        "must_0": "Does the main animal have a short tail?",
        "never_0": "Does the main animal have or show large upright bat ears?",
    }
    assert wrong_traits(traits, {"must_0": False, "never_0": True}) == [
        "missing a short tail",
        "has large upright bat ears",
    ]
    assert wrong_traits(traits, {"must_0": True, "never_0": False}) == []


def test_only_questions_the_reference_answers_right_are_trusted():
    questions = {"must_0": "short tail?", "must_1": "slim legs?", "never_0": "long tail?", "never_1": "bat ears?"}
    answers = {"must_0": True, "must_1": False, "never_0": False, "never_1": True}
    assert trusted(questions, answers) == {"must_0": "short tail?", "never_0": "long tail?"}


def test_a_subject_edit_names_the_traits_and_keeps_the_scene():
    text = subject_edit({"must": ["a short tail"]}, ["has a long tail"])
    assert "a short tail" in text and "replace a long tail with a short tail" in text and "the scene" in text


def test_another_individual_is_repainted_as_the_main_character():
    text = subject_edit({"must": ["a short tail"]}, [f"{OTHER}: white legs"])
    assert text.startswith("Repaint the animal as the exact individual in picture 2") and "leg colours" in text


def test_a_subject_unlike_every_subject_shot_is_another_individual():
    assert not_anchor([0.62, 0.83]) == "" and not_anchor([None, None]) == ""
    assert not_anchor([0.48, 0.5]).startswith(OTHER) and "0.50" in not_anchor([0.48, 0.5])


def test_each_fix_is_said_once_and_only_positively():
    text = subject_edit({"must": ["a short tail"]}, [f"{OTHER} (0.6)", f"{OTHER} (0.7)", "has a toy-sized body"])
    assert text.count("Repaint the animal") == 1 and "toy-sized" not in text


def test_a_wrong_trait_leads_with_the_matching_must_trait():
    text = subject_edit({"must": ["a short tail", "small ears folded back"]}, ["has large ears standing straight up"])
    assert text.startswith("Change only this: replace large ears standing straight up with small ears folded back")


def test_positive_keeps_only_what_the_picture_shows():
    text = "a grenade exploding as a dark plume of earth, no comic lines, no starburst, doughboys ducking"
    assert positive(text) == "a grenade exploding as a dark plume of earth, doughboys ducking."


def test_a_redraw_gives_each_picture_one_role_and_keeps_the_line():
    line = "A grenade wounded him in the leg."
    text = redraw_text("A dog in a trench, never cartoon.", line, ["a stub tail"], "A grey plume of smoke.")
    assert f'It shows the moment "{line}"' in text
    assert text.startswith("Repaint Picture 1 in the painting style of Picture 2")
    assert "Picture 3: a stub tail." in text and "A grey plume of smoke." in text and "cartoon" not in text


def test_a_swap_takes_the_animal_from_the_second_image_and_keeps_the_rest():
    text = swap_text(["a stub tail"])
    assert text.startswith("Replace the animal in the first image with the animal from the second image")
    assert "a stub tail" in text and "Keep everything else in the first image" in text


def test_the_bar_sits_between_the_labelled_classes():
    assert fit_bar([0.83, 0.84], [0.48, 0.73], 0.78) == (0.78, "from 2 same and 2 other labels")
    assert fit_bar([0.9], [0.7], 0.78)[0] == 0.8


def test_the_bar_falls_back_but_never_at_an_other_individual():
    assert fit_bar([], [], 0.78) == (0.78, "(fallback: no labels)")
    assert fit_bar([0.9], [], 0.78) == (0.78, "(fallback: no other labels)")
    assert fit_bar([0.7], [0.8], 0.78) == (0.81, "(fallback: labels overlap)")
    assert fit_bar([], [0.5], 0.78) == (0.78, "(fallback: no same labels)")
    assert fit_bar([0.805], [0.8], 0.5)[0] == 0.81  # a midpoint too close to the other label


def test_a_pose_joins_only_at_or_above_the_best_other_individual():
    from nonsensical_studio.domain.stills.subject import pose_accepted

    assert pose_accepted(0.74, [0.6, 0.73], [], [0.7]) == ""
    assert pose_accepted(0.73, [0.73], [], []) == ""
    assert "below 0.73" in pose_accepted(0.70, [0.6, 0.73], [], [])
    assert pose_accepted(0.9, [0.73], ["missing a short tail"], []) == "missing a short tail"
    assert pose_accepted(None, [0.73], [], []) == "subject not found"


def test_a_pose_another_individual_matches_as_well_stays_out():
    from nonsensical_studio.domain.stills.subject import pose_accepted

    assert pose_accepted(0.80, [0.73], [], [0.80]) == "another individual scores 0.80 against this pose"
    assert pose_accepted(0.80, [0.73], [], [0.79, 0.5]) == ""


def test_without_a_measured_other_individual_no_pose_joins():
    from nonsensical_studio.domain.stills.subject import pose_accepted

    assert "no labelled other individual" in pose_accepted(0.99, [], [], [])


def test_pose_text_by_image_order():
    from nonsensical_studio.domain.stills.subject import pose_text

    real = pose_text(["a short tail"])
    assert real.startswith("The animal from the second image in the exact pose and framing of the subject in the first")
    assert "a short tail" in real
    assert pose_text([], "standing on a crate").startswith("The animal from the first image standing on a crate:")
