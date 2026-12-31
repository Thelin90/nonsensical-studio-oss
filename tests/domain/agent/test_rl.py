from nonsensical_studio.domain.agent.policy import ShotState, record
from nonsensical_studio.domain.agent.rl import agent_state, bucket, ladder_fix, step_reward, terminal


def test_the_state_is_a_summary_of_the_history():
    s = ShotState(2, "line", still_ok=False)
    record(s, "check_still", "", "judge fails; likeness 0.61")
    record(s, "edit_still", "fix the ears", "main character swapped in: best likeness 0.72 of 3")
    state = agent_state(s, fault="other", swaps=1)
    assert state["tools_tried"] == ["check_still", "edit_still"] and state["last_tool"] == "edit_still"
    assert state["likeness"] == 0.72 and state["likeness_trend"] == "up" and state["swaps"] == 1
    assert state["budget_left"]["edit_still"] == 5 and state["still_ok"] is False
    assert bucket(state) == "other:1" and bucket(agent_state(ShotState(1, "x"))) == "none:0"


def test_the_ladder_swaps_first_then_the_look_rung_then_a_redraw_once_stuck():
    assert ladder_fix(["swap", "match", "redraw", "edit"], "match", True) == "swap"
    assert ladder_fix(["match", "redraw", "edit"], "match", True) == "match"
    assert ladder_fix(["redraw", "edit"], "", True) == "redraw"
    assert ladder_fix(["redraw", "edit"], "", False) == "edit"


def test_step_rewards_pay_for_a_finish_and_a_passing_check_and_charge_gpu_minutes():
    assert step_reward("finish", "finished", True, None) == 1.0
    assert step_reward("give_up", "gave up: no swaps left", False, None) == -1.0
    assert step_reward("check_still", "judge passes", True, 1.0) == 0.19
    assert step_reward("animate", "error: OOM", None, 30.0) == -0.5


def test_the_terminal_reward_comes_from_human_labels_on_each_attempts_last_step():
    steps = [{"run_id": r, "shot": shot, "n": n, "still_sha": sha}
             for r, shot, n, sha in (("a", 1, 1, "s0"), ("a", 1, 2, "s1"), ("b", 1, 1, "s2"), ("b", 2, 1, "s3"),
                                     ("b", 3, 1, "s4"))]  # fmt: skip
    stills = [
        {"sha": sha, "category": c, "by": by}
        for sha, c, by in (("s1", "other_subject", "human"), ("s3", "good", "human"), ("s4", "good", "agent"))
    ]
    takes = [{"shot": 1, "picked": True, "label": "good", "by": "human"}]
    assert terminal(steps, stills, takes) == {("a", 1, 2): -1.0, ("b", 1, 1): 1.0, ("b", 2, 1): 1.0}
