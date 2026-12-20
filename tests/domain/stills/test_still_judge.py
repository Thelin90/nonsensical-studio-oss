from nonsensical_studio.domain.stills.still_judge import eval_still_judge, verdict


def test_still_judge_blocks_severity_three_and_is_scored_on_owner_labels() -> None:
    v = verdict({"issues": [{"category": "period_wrong", "severity": 3, "what": "red insignia"},
                            {"category": "fake_signature", "severity": 1, "what": "tiny"},
                            {"category": "not_a_category", "severity": 3}]})  # fmt: skip
    assert not v.passed and v.categories == ["period_wrong"]
    ok = verdict({"issues": [{"category": "too_clean", "severity": 2}]})
    labels = [{"sha": "a", "shot": 6, "category": "period_wrong", "note": "red badges"},
              {"sha": "b", "shot": 2, "category": "good", "note": ""},
              {"sha": "c", "shot": 7, "category": "too_clean", "note": "clean war"}]  # fmt: skip
    report = eval_still_judge(labels, {"a": v, "b": ok, "c": ok})
    assert (report["caught"], report["faults"], report["false_alarms"], report["goods"]) == (1, 2, 0, 1)
