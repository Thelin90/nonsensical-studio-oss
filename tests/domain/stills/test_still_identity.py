from nonsensical_studio.domain.stills.still_identity import DEFAULT_THRESHOLD, eval_rows, flagged, learn_threshold


def test_still_identity_threshold_is_learned_from_labels() -> None:
    assert learn_threshold([]) == DEFAULT_THRESHOLD
    assert learn_threshold([(0.54, "wrong_subject"), (0.70, "good")]) == 0.62
    assert learn_threshold([(0.60, "wrong_subject"), (0.55, "good")]) == 0.61  # overlap: catch every wrong one
    assert flagged({1: 1.0, 2: 0.5, 3: None, 4: 0.8}, 0.62, reference=1) == [2, 3]
    rows = eval_rows({2: 0.5, 4: 0.8}, {2: "wrong_subject", 4: "good"}, 0.62)
    assert all(r["ok"] for r in rows)
