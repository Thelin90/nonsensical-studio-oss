from nonsensical_studio.domain.stills.subject import reference_shot, traits_text


def test_traits_become_judge_rules():
    text = traits_text({"must": ["a stub tail", "small ears"], "never": ["a long tail"]})
    assert "must have, in every picture: a stub tail; small ears." in text
    assert "never show: a long tail (wrong_subject, severity 3)" in text


def test_no_traits_no_rules():
    assert traits_text({}) == ""


def test_reference_names_a_shot_or_a_file():
    assert reference_shot("2") == 2
    assert reference_shot("refs/subject.png") == 0
