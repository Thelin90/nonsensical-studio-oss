from nonsensical_studio.application.agent.run_agent import run_agent
from nonsensical_studio.domain.agent.policy import ShotState


def _tools(calls):
    def check(s, _):
        calls.append("check")
        s.still_ok = calls.count("edit") > 0  # the still passes once it has been edited
        return "ok" if s.still_ok else "long tail"

    def edit(s, _):
        calls.append("edit")
        s.still_ok = None
        return "edited"

    def plan(s, _):
        s.planned = True
        return "planned"

    def animate(s, _):
        calls.append("animate")
        s.clip_ok = True
        return "using seed 1"

    return {"check_still": check, "edit_still": edit, "plan_motion": plan, "animate": animate}


def _first_allowed(state, tools):
    return {"tool": next(iter(tools)), "instruction": "remove the long tail", "why": "test"}


def test_the_loop_fixes_the_still_before_animating_and_finishes():
    calls, events = [], []
    state = ShotState(2, "line")
    assert run_agent(state, _first_allowed, _tools(calls), events.append) == "finished"
    assert calls == ["check", "edit", "check", "animate"]
    assert [e["tool"] for e in events][-1] == "finish"


def test_a_tool_that_is_not_allowed_is_refused_and_remembered():
    state, events = ShotState(2, "line"), []
    wants_gpu = iter([{"tool": "animate", "instruction": "", "why": ""}, {"tool": "give_up", "instruction": "x"}])
    assert run_agent(state, lambda s, t: next(wants_gpu), _tools([]), events.append) == "gave up: x"
    assert events[0]["result"].startswith("refused")


def test_a_tool_error_is_one_failed_step():
    calls, events = [], []
    tools = _tools(calls)

    def broken(s, _):
        raise RuntimeError("animation failed for 04.png")

    tools["check_still"] = broken
    state = ShotState(4, "line")
    assert run_agent(state, _first_allowed, tools, events.append).startswith("gave up")
    assert events[0]["result"].startswith("error: RuntimeError: animation failed")


def test_a_give_up_without_a_reason_names_the_last_step():
    state, events = ShotState(2, "line", history=["1. edit_still() -> traits wrong: long tail"]), []
    give_up = iter([{"tool": "give_up", "instruction": ""}])
    assert run_agent(state, lambda s, t: next(give_up), _tools([]), events.append).endswith("traits wrong: long tail")
