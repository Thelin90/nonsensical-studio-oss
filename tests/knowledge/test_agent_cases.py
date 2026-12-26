from pathlib import Path

import yaml

from nonsensical_studio.application.agent.eval_agent import eval_agent


def test_every_research_case_expects_a_tool_the_rules_allow() -> None:
    cases = yaml.safe_load((Path(__file__).parents[2] / "knowledge" / "agent_cases.yaml").read_text())
    research = [c for c in cases if c.get("agent") == "research"]
    assert len(research) >= 5
    rows, score = eval_agent(research, lambda s, tools, c: {"tool": next(iter(tools)), "instruction": ""})
    assert score == 1.0, [r["id"] for r in rows if not r["ok"]]
