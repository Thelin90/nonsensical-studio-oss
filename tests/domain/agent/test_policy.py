from nonsensical_studio.domain.agent.policy import BUDGET, ShotState, allowed, record, step_schema


def test_still_comes_first_and_a_failing_still_can_only_be_edited():
    s = ShotState(1, "line")
    assert allowed(s) == ["check_still", "give_up"]
    s.still_ok = False
    assert allowed(s) == ["edit_still", "give_up"]


def test_no_gpu_time_before_a_plan_and_finish_only_after_a_passing_clip():
    s = ShotState(1, "line", still_ok=True)
    assert "animate" not in allowed(s) and "finish" not in allowed(s)
    s.planned = True
    assert "animate" in allowed(s) and "finish" not in allowed(s)
    s.clip_ok = True
    assert allowed(s)[0] == "finish"


def test_a_spent_budget_removes_the_tool():
    s = ShotState(1, "line", still_ok=True, planned=True)
    for _ in range(BUDGET["animate"]):
        record(s, "animate", "", "no usable take")
    assert "animate" not in allowed(s)
    assert s.history[-1].startswith(f"{BUDGET['animate']}. animate")


def test_the_schema_only_offers_allowed_tools():
    assert step_schema(["edit_still", "give_up"])["properties"]["tool"]["enum"] == ["edit_still", "give_up"]


def test_a_kept_motion_is_never_re_planned():
    s = ShotState(4, "line", still_ok=True, planned=True, motion_seed=1)
    assert "plan_motion" not in allowed(s) and "animate" in allowed(s)
