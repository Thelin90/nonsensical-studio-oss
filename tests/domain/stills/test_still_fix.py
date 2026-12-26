from nonsensical_studio.domain.stills.still_fix import better, instruction, needs_reference, severe_issues


def test_still_fix_builds_an_edit_from_severe_issues_and_keeps_only_improvements() -> None:
    reasons = (
        "[3] wrong_subject: Centre: a long-haired animal; it should be a short-haired one.; "
        "[1] fake_signature: tiny scribble; "
        "[3] period_wrong: red collar badges; they should be brass."
    )
    assert [c for c, _ in severe_issues(reasons)] == ["wrong_subject", "period_wrong"]
    text = instruction(reasons)
    assert "1) Centre: a long-haired animal" in text and "2) red collar badges" in text and "scribble" not in text
    assert needs_reference(reasons) and not needs_reference("[3] too_clean: no smoke")
    assert better(["a", "b"], ["a"]) and not better(["a"], ["a", "c"]) and not better(["a"], ["a"])
    assert better(["a"], [])
