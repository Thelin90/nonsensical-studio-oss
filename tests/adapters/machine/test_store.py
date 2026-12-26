from pathlib import Path

import pytest

from nonsensical_studio.adapters.machine.store import SqliteMachine


def test_add_is_idempotent_and_finish_moves_once(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db", now=lambda: "2026-01-01T09:00:00")
    assert store.add("a-topic") and not store.add("a-topic")
    run = store.start("a-topic", "research")
    assert store.finish(run, "a-topic", "idea", "researched", "ok")
    assert not store.finish(run, "a-topic", "idea", "researched", "ok")  # already moved: a no-op
    assert [r["state"] for r in store.topics()] == ["researched"]
    assert store.steps()[0] | {"id": 0} == {"id": 0, "topic": "a-topic", "step": "research",
                                           "start": "2026-01-01T09:00:00", "end": "2026-01-01T09:00:00",
                                           "result": "ok", "error": ""}  # fmt: skip
    assert store.started_today() == {"research": 1}
    with pytest.raises(ValueError, match="not a transition"):
        store.finish(store.start("a-topic", "x"), "a-topic", "researched", "published")


def test_state_survives_a_new_connection(tmp_path: Path) -> None:
    SqliteMachine(tmp_path / "machine.db").add("a-topic")
    assert SqliteMachine(tmp_path / "machine.db").topics()[0]["state"] == "idea"
