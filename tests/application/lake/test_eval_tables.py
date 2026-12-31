import json
from pathlib import Path

from nonsensical_studio.application.lake.build_lake import eval_tables


def test_each_agent_step_becomes_a_bronze_row_with_its_trace_ids(tmp_path: Path) -> None:
    step = {"run_id": "r1", "topic": "t", "shot": 3, "n": 1, "tool": "check_still", "trace_ids": ["a", "b"],
            "models": {"thinker": "m"}, "state": {"fault": "look"}, "propensity": 1.0}  # fmt: skip
    rows = eval_tables(tmp_path, [], [step])["brz_trajectory_step"]
    assert rows[0]["shot"] == 3 and json.loads(rows[0]["trace_ids"]) == ["a", "b"] and rows[0]["propensity"] == 1.0
    assert json.loads(rows[0]["state"]) == {"fault": "look"}
    assert eval_tables(tmp_path, [])["brz_trajectory_step"] == []
