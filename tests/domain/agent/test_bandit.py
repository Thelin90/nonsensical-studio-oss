import random

from nonsensical_studio.domain.agent.bandit import choose, ips, logged, posterior, probabilities, replay, update
from nonsensical_studio.domain.agent.rl import ladder_fix

FIX = {"decision": "fix", "bucket": "look:0", "arms": ["match", "redraw", "edit"], "ladder": "match"}


def test_with_no_evidence_the_bandit_picks_the_hand_ladders_arm():
    rng = random.Random(7)
    for arms, rung, stuck in ((["swap", "match", "edit"], "match", False), (["redraw", "edit"], "", True),
                              (["redraw", "edit"], "", False)):  # fmt: skip
        d = {"decision": "fix", "bucket": "x:0", "arms": arms, "ladder": ladder_fix(arms, rung, stuck)}
        assert {choose({}, d, rng)[0] for _ in range(200)} == {d["ladder"]}
    assert probabilities({}, FIX)["match"] > 0.99 and posterior({}, "fix", "b", "edit", "match") == (1.0, 6.0)


def test_failures_of_the_ladders_arm_move_the_choice_to_another_arm():
    ev: dict = {}
    for _ in range(12):
        ev = update(ev, "fix", "look:0", "match", 0.0)
        ev = update(ev, "fix", "look:0", "redraw", 1.0)
    assert probabilities(ev, FIX)["redraw"] > 0.7  # discounting keeps about 20 updates of evidence per bucket
    assert probabilities(ev, FIX | {"bucket": "other:0"})["match"] > 0.99  # another bucket keeps its prior


def test_old_evidence_fades_only_in_its_own_bucket():
    ev = update({("fix", "b", "edit"): (10.0, 0.0), ("seeds", "b", "3"): (4.0, 0.0)}, "fix", "b", "match", 0.25, 0.5)
    assert ev == {
        ("fix", "b", "edit"): (5.0, 0.0),
        ("seeds", "b", "3"): (4.0, 0.0),
        ("fix", "b", "match"): (0.25, 0.75),
    }


def test_choose_is_seeded_and_returns_its_propensity():
    ev = {("fix", "look:0", "match"): (0.0, 6.0)}
    first, second = choose(ev, FIX, random.Random(3)), choose(ev, FIX, random.Random(3))
    assert first == second and 0 < first[1] <= 1


def test_a_logged_fix_is_rewarded_by_the_check_after_it():
    def step(n, tool, still_ok=None, decisions=None, gpu=None):
        return {"run_id": "r", "shot": 1, "n": n, "tool": tool, "state": {"still_ok": still_ok}, "decisions": decisions,
                "gpu_minutes": gpu}  # fmt: skip

    fix = FIX | {"arm": "redraw", "propensity": 0.5}
    steps = [step(1, "edit_still", False, [fix], 10.0), step(2, "check_still"), step(3, "plan_motion", True),
             step(4, "edit_still", False, [fix]), step(5, "give_up")]  # fmt: skip
    assert [c["reward"] for c in logged(steps)] == [0.9, 0.0]


def test_ips_weighs_each_reward_by_how_much_more_the_policy_picks_the_logged_arm():
    log = [{"arm": "a", "propensity": 0.5, "reward": 1.0}, {"arm": "b", "propensity": 0.5, "reward": 0.0}]
    assert ips(log, lambda d: {"a": 1.0}) == 1.0 and ips(log, lambda d: {"b": 1.0}) == 0.0
    assert ips(log, lambda d: {"a": 0.5, "b": 0.5}) == 0.5 and ips([], lambda d: {}) == 0.0


def test_an_attempt_i_labelled_bad_pays_nothing_and_replay_rebuilds_the_evidence():
    fix = FIX | {"arm": "match", "propensity": 1.0}
    steps = [
        {"run_id": "r", "shot": 1, "n": 1, "tool": "edit_still", "state": {}, "decisions": [fix], "reward": 0.9},
        {"run_id": "r", "shot": 1, "n": 2, "tool": "check_still", "state": {}},
        {"run_id": "r", "shot": 1, "n": 3, "tool": "finish", "state": {"still_ok": True}, "terminal_reward": -1.0},
    ]
    choices = logged(steps)  # the shaped step reward of 0.9 is never read
    assert [c["reward"] for c in choices] == [0.0]
    assert replay(choices) == {("fix", "look:0", "match"): (0.0, 1.0)}
