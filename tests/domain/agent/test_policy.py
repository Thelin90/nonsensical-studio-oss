from nonsensical_studio.domain.agent.policy import BUDGET, ShotState, allowed, record, step_schema


def test_still_comes_first_and_a_failing_still_can_only_be_edited():
    s = ShotState(1, "line")
    assert allowed(s) == ["check_still", "give_up"]
    s.still_ok = False
    assert allowed(s) == ["edit_still", "give_up"]


def test_no_gpu_time_before_a_plan_and_finish_only_after_a_passing_clip():
    s = ShotState(1, "line", still_ok=True)
    assert allowed(s) == ["plan_motion", "give_up"]
    s.planned = True
    assert "animate" in allowed(s) and "finish" not in allowed(s)
    s.clip_ok = True
    assert allowed(s) == ["finish", "give_up"]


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


def test_a_passing_still_is_edited_again_only_after_a_take_shows_a_problem():
    s = ShotState(1, "line", still_ok=True, planned=True)
    assert "edit_still" not in allowed(s)
    record(s, "animate", "", "seed 1: barely moves (motion 0.02) | no usable take")
    assert "edit_still" not in allowed(s)  # a motion failure needs a new plan, not a new picture
    record(s, "animate", "", "seed 1: the subject turned into another look (identity fell 0.36) | no usable take")
    assert "edit_still" in allowed(s)


def test_a_fresh_plan_is_animated_before_planning_again():
    s = ShotState(1, "line", still_ok=True, planned=True)
    record(s, "plan_motion", "", "new prompt: the animal blinks")
    assert allowed(s) == ["animate", "give_up"]


def test_the_research_agent_lints_each_script_and_stops_after_three_rewrites():
    from nonsensical_studio.domain.agent.policy import ScriptState, script_allowed

    s = ScriptState("t", dossier=True, written=True)
    assert script_allowed(s) == ["lint_script"]  # nothing failed: the only way is forward
    s.lint = ["line 3 is tied to no event"]
    assert script_allowed(s) == ["write_script", "give_up"]
    s.spent["write_script"] = 4  # the first draft and 3 rewrites
    assert script_allowed(s) == []
    s.lint, s.subject, s.packaged = [], True, True
    assert script_allowed(s) == ["finish"]
    s.history.append("5. package() -> error: OSError: disk full")
    assert script_allowed(s) == ["finish", "give_up"]


def test_a_missing_part_coming_back_is_a_look_failure():
    from nonsensical_studio.domain.agent.policy import ShotState, look_failed

    s = ShotState(1, "line", history=["1. animate() -> the missing part appeared (CLIP 0.20)"])
    assert look_failed(s)
