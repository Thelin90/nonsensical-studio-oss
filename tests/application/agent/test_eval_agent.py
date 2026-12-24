from nonsensical_studio.application.agent.eval_agent import eval_agent, state_of

CASES = [
    {
        "id": "long-tail",
        "shot": 2,
        "still_ok": False,
        "history": ["1. check_still() -> long tail"],
        "expect": ["edit_still"],
    },
    {"id": "clip-passes", "shot": 1, "still_ok": True, "planned": True, "clip_ok": True, "expect": ["finish"]},
]


def test_a_case_becomes_the_state_the_agent_sees():
    s = state_of(CASES[0])
    assert s.still_ok is False and s.history == ["1. check_still() -> long tail"]


def test_the_score_is_the_share_of_right_tools():
    rows, score = eval_agent(CASES, lambda s, tools, case: {"tool": next(iter(tools)), "instruction": ""})
    assert [r["ok"] for r in rows] == [True, True] and score == 1.0
    rows, score = eval_agent(CASES, lambda s, tools, case: {"tool": "give_up", "instruction": ""})
    assert score == 0.0
