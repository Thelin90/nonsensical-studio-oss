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


def test_a_right_tool_with_a_forbidden_word_is_a_miss():
    case = {"id": "c", "shot": 2, "line": "l", "still_ok": False, "expect": ["edit_still"], "forbid": ["striped"]}
    answer = {"tool": "edit_still", "instruction": "add a white striped figure"}
    rows, score = eval_agent([case], lambda s, c, t: answer)
    assert score == 0.0 and not rows[0]["ok"]


def test_research_cases_use_the_research_agent_rules():
    case = {"id": "r", "agent": "research", "topic": "t", "dossier": True, "written": True, "lint": ["x"],
            "expect": ["write_script"]}  # fmt: skip
    rows, score = eval_agent([case], lambda s, tools, c: {"tool": next(iter(tools)), "instruction": ""})
    assert rows[0]["picked"] == "write_script" and score == 1.0
