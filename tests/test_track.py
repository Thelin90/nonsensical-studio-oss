import json
from pathlib import Path

import pytest

from nonsensical_studio import main


def test_track_logs_scores_and_keeps_each_disagreement_once_per_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "SCORES", tmp_path / "logs" / "scores.jsonl")
    monkeypatch.setattr(main, "OPPORTUNITIES", tmp_path / "datasets" / "ft.jsonl")
    score = {"caught": 20, "faults": 21, "false_alarms": 0, "goods": 1}
    miss = {"id": "abc", "owner": "wrong_place", "judge": "looks fine"}
    main._track("still", "S-1", score, [miss])
    main._track("still", "S-1", score, [miss])  # same judge, same miss: not stored twice
    main._track("still", "S-2", score, [miss])  # a new judge version that still misses it: stored again
    scores = [json.loads(x) for x in main.SCORES.read_text().splitlines()]
    opportunities = [json.loads(x) for x in main.OPPORTUNITIES.read_text().splitlines()]
    assert [s["version"] for s in scores] == ["S-1", "S-1", "S-2"]
    assert [(o["id"], o["version"]) for o in opportunities] == [("abc", "S-1"), ("abc", "S-2")]
