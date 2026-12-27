from pathlib import Path
from typing import Any

import pytest

from nonsensical_studio.adapters.machine.store import SqliteMachine
from nonsensical_studio.application.agent.continuity import CONSUMER, caught_up, judge_pending


def test_the_judge_resumes_after_a_kill_without_repeating_findings(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db")
    for shot in (1, 2):
        store.emit("a-topic", "still_changed", {"shot": shot})
    seen: list[int] = []

    def judge(event: dict[str, Any]) -> list[dict[str, Any]]:
        if (shot := event["payload"]["shot"]) == 2 and not seen.count(2):
            seen.append(2)
            raise RuntimeError("killed")
        seen.append(shot)
        return [{"topic": "a-topic", "shot": shot, "kind": "trait", "reason": "long tail"}]

    with pytest.raises(RuntimeError):
        judge_pending(store, judge)
    assert not caught_up(store, "a-topic")
    assert judge_pending(SqliteMachine(tmp_path / "machine.db"), judge) == 1  # only the unfinished event
    assert caught_up(store, "a-topic") and [f["shot"] for f in store.findings("a-topic")] == [1, 2]
    assert {f["by"] for f in store.findings("a-topic")} == {CONSUMER}
