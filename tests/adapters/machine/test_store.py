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


def test_a_step_is_recorded_with_its_progress_and_event_and_replays_in_order(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "m.db")
    run = store.open_run("t", "0.7.5", {"thinker": "m"})
    step = {
        "tool": "edit_still",
        "instruction": "x",
        "why": "y",
        "result": "edited",
        "still_sha": "ab",
        "trace_ids": ["1"],
    }
    store.record_step(run, "t", 5, step, {"spent": {"edit_still": 1}}, "still_changed")
    store.record_step(run, "t", 5, step | {"tool": "check_still", "trace_ids": []}, {"spent": {}})
    rows = store.trajectory("t", 5)
    assert [(r["n"], r["tool"]) for r in rows] == [(1, "edit_still"), (2, "check_still")]
    assert rows[0]["trace_ids"] == ["1"] and rows[0]["engine"] == "0.7.5" and rows[0]["models"] == {"thinker": "m"}
    assert store.progress("t")[5] == {"spent": {}} and [e["kind"] for e in store.events("judge")] == ["still_changed"]


def test_a_new_run_after_a_kill_starts_its_own_steps(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "m.db")
    step = {"tool": "check_still", "result": "ok", "still_sha": "ab", "trace_ids": []}
    for run in (store.open_run("t", "1", {}), SqliteMachine(tmp_path / "m.db").open_run("t", "1", {})):
        store.record_step(run, "t", 1, step, {})
    assert [r["n"] for r in store.trajectory("t")] == [1, 1]


def test_a_step_keeps_what_a_learner_needs_and_an_older_database_gains_the_columns(tmp_path: Path) -> None:
    import sqlite3

    old = sqlite3.connect(tmp_path / "m.db")
    columns = "run_id, topic, shot, n, tool, instruction, why, result, still_sha, trace_ids, ts"
    old.execute(f"CREATE TABLE trajectory_steps ({columns}, PRIMARY KEY (run_id, shot, n))")
    old.commit()
    store = SqliteMachine(tmp_path / "m.db")
    run = store.open_run("t", "1", {})
    plain = {"tool": "check_still", "result": "ok", "still_sha": "ab", "trace_ids": ["t1"]}
    store.record_step(run, "t", 1, plain, {})  # an older runner's step: its learner fields stay empty
    learner = {"state": {"fault": "look"}, "action": "edit_still:match", "propensity": 1.0,
               "decisions": [{"decision": "fix", "arm": "match"}], "gpu_minutes": 2.5, "reward": -0.025,
               "reward_version": "r1"}  # fmt: skip
    store.record_step(run, "t", 1, plain | {"tool": "edit_still"} | learner, {})
    store.set_terminal({(run, 1, 2): 1.0})
    first, second = store.trajectory("t")
    assert first["state"] is None and first["reward"] is None and first["trace_ids"] == ["t1"]
    assert second["state"] == {"fault": "look"} and second["decisions"][0]["arm"] == "match"
    assert (second["action"], second["gpu_minutes"], second["terminal_reward"]) == ("edit_still:match", 2.5, 1.0)


def test_the_bandit_evidence_is_kept_per_topic(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "m.db")
    store.save_evidence("t", {("fix", "look:0", "match"): (1.5, 0.5)})
    store.save_evidence("t", {("fix", "look:0", "match"): (2.0, 0.5)})
    assert SqliteMachine(tmp_path / "m.db").evidence("t") == {("fix", "look:0", "match"): (2.0, 0.5)}
    assert store.evidence("other") == {}
