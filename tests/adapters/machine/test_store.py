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


def test_progress_is_kept_per_shot_until_the_shot_is_done(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db")
    store.save_progress("a-topic", 5, {"spent": {"edit_still": 2}, "history": ["edited"]})
    store.save_progress("other", 5, {"spent": {}})
    assert SqliteMachine(tmp_path / "machine.db").progress("a-topic") == {5: {"spent": {"edit_still": 2},
                                                                             "history": ["edited"]}}  # fmt: skip
    store.save_progress("a-topic", 5, None)
    assert store.progress("a-topic") == {} and store.progress("other")


def test_a_consumer_reads_past_its_mark_and_findings_stay_open_until_resolved(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db")
    first = store.emit("a-topic", "still_changed", {"shot": 1})
    store.emit("other", "still_changed", {"shot": 2})
    assert [e["payload"] for e in store.events("judge", "a-topic")] == [{"shot": 1}]
    store.consume("judge", first, [{"topic": "a-topic", "shot": 1, "kind": "trait", "reason": "long tail"}])
    store.consume("judge", first - 1, [])  # an older mark never moves it back
    assert store.mark("judge") == first and store.mark("judge", "a-topic") == 0 and store.mark("judge", "other") == 1
    assert [(f["shot"], f["by"]) for f in SqliteMachine(tmp_path / "machine.db").findings("a-topic")] == [(1, "judge")]
    store.resolve("a-topic", 1)
    assert store.findings("a-topic") == []
