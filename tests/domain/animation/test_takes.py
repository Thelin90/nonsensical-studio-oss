from nonsensical_studio.domain.animation.takes import (
    caught,
    eval_table,
    explicit,
    labelled,
    latest,
    preference_pairs,
    take_key,
)


def test_takes_are_keyed_by_prompt_still_and_length() -> None:
    assert take_key("breeze", b"png", 49) == take_key("breeze", b"png", 49)
    assert len({take_key("breeze", b"png", 49), take_key("wind", b"png", 49), take_key("breeze", b"PNG", 49),
                take_key("breeze", b"png", 81)}) == 4  # fmt: skip
    assert take_key("breeze", b"png", 49, "") == take_key("breeze", b"png", 49)  # old takes keep their key
    assert take_key("breeze", b"png", 49, "fastwan") != take_key("breeze", b"png", 49)  # a new model, new takes


def test_manifest_folds_labels_picks_and_evals_and_makes_preference_pairs() -> None:
    events = [
        {"event": "take", "clip": "a", "shot": 5, "problems": []},
        {"event": "take", "clip": "b", "shot": 5, "problems": []},
        {"event": "pick", "clip": "a", "shot": 5},
        {"event": "pick", "clip": "b", "shot": 5},
        {"event": "label", "clip": "a", "shot": 5, "category": "shape_change", "note": "grows upwards"},
        {"event": "label", "clip": "b", "shot": 5, "category": "good"},
        {"event": "eval", "clip": "a", "shot": 5, "problems": [], "judge": {"passed": False}},
    ]
    takes = latest(events)
    assert not takes["a"]["picked"] and takes["b"]["picked"]
    assert caught(takes["a"]) and not caught(takes["b"])
    assert eval_table(labelled(events)) == {
        "shape_change": {"takes": 1, "rejected": 1},
        "good": {"takes": 1, "rejected": 0},
    }
    assert preference_pairs(events) == [
        {"shot": 5, "chosen": "b", "rejected": "a", "why": "shape_change", "rejected_keeps": []}
    ]


def test_claude_labels_are_pending_not_ground_truth() -> None:
    assert not explicit({"by": "claude-by-eye"})
    assert explicit({"by": "human"})
    events = [
        {"event": "take", "clip": "a", "shot": 1},
        {"event": "take", "clip": "b", "shot": 1},
        {"event": "label", "clip": "a", "shot": 1, "category": "good", "by": "human"},
        {"event": "label", "clip": "b", "shot": 1, "category": "limb_loss", "by": "claude-by-eye"},
    ]
    assert preference_pairs(events) == []


def test_a_label_can_keep_the_good_part_of_a_bad_take():
    from nonsensical_studio.domain.animation.takes import latest, preference_pairs

    events = [
        {"event": "take", "clip": "a.mp4", "shot": 4, "seed": 1},
        {"event": "take", "clip": "b.mp4", "shot": 4, "seed": 2},
        {"event": "label", "clip": "a.mp4", "shot": 4, "category": "wrong_subject", "keep": ["motion"]},
        {"event": "label", "clip": "b.mp4", "shot": 4, "category": "good"},
    ]
    assert latest(events)["a.mp4"]["keep"] == ["motion"]
    assert preference_pairs(events)[0]["rejected_keeps"] == ["motion"]


def test_a_pick_moves_a_take_to_the_shot_it_now_plays_in():
    events = [
        {"event": "take", "clip": "a.mp4", "shot": 5},
        {"event": "pick", "clip": "a.mp4", "shot": 4, "by": "eye"},
    ]
    assert latest(events)["a.mp4"]["shot"] == 4
