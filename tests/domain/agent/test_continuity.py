from nonsensical_studio.domain.agent.continuity import REOPENS, reopen


def test_a_finding_reopens_its_shot_until_the_cap_then_goes_to_the_owner() -> None:
    findings = [{"shot": 1, "reason": "long tail"}, {"shot": 3, "reason": "no medal"}]
    shots, owner = reopen(findings, {3: REOPENS})
    assert shots == {1} and owner == [{"shot": 3, "reason": "no medal"}]
