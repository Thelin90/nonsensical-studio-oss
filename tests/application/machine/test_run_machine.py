from pathlib import Path

import pytest

from nonsensical_studio.adapters.machine.store import SqliteMachine
from nonsensical_studio.application.machine.run_machine import run_once


def _store(tmp_path: Path, day: str = "2026-01-01") -> SqliteMachine:
    return SqliteMachine(tmp_path / "machine.db", now=lambda: f"{day}T09:00:00")


def _ok(topic: str) -> str:
    return "ok"


STEPS = {"research": _ok, "script": _ok, "produce": _ok, "review": _ok, "publish": _ok}


def _state(store: SqliteMachine, topic: str = "a-topic") -> str:
    return next(r["state"] for r in store.topics() if r["topic"] == topic)


def test_a_killed_step_runs_again_once_and_the_log_keeps_both_runs(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.add("a-topic")

    def killed(topic: str) -> str:
        raise KeyboardInterrupt  # the process stops midway: nothing is caught or recorded

    with pytest.raises(KeyboardInterrupt):
        run_once(store, STEPS | {"research": killed})
    assert _state(store) == "idea"
    store = _store(tmp_path)  # a new process
    assert run_once(store, STEPS) == "a-topic research: ok -> researched"
    runs = [(s["step"], s["end"] is not None) for s in store.steps()]
    assert runs == [("research", False), ("research", True)]


def test_an_error_retries_then_fails_the_topic(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.add("a-topic")

    def broken(topic: str) -> str:
        raise RuntimeError("disk full")

    budget = {"research": 9}
    assert run_once(store, STEPS | {"research": broken}, budget=budget).endswith("disk full -> idea")
    assert store.topics()[0]["attempts"] == 1
    run_once(store, STEPS | {"research": broken}, budget=budget)
    assert run_once(store, STEPS | {"research": broken}, budget=budget).endswith("-> failed")


def test_an_unbuilt_step_fails_its_topic_and_the_machine_moves_on(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.add("a-topic")
    store.add("b-topic")
    steps = {k: v for k, v in STEPS.items() if k != "script"}
    run_once(store, steps)
    assert run_once(store, steps) == "a-topic script: not built yet -> failed"
    assert run_once(store, steps, budget={"research": 2}) == "b-topic research: ok -> researched"


def _to_review(store: SqliteMachine) -> None:
    store.add("a-topic")
    for _ in range(4):
        run_once(store, STEPS)
    assert _state(store) == "awaiting_review"


def test_approve_then_publish_ends_at_published_for_a_folder(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _to_review(store)
    assert run_once(store, STEPS).startswith("nothing to run")  # waits for the owner
    assert store.approve("a-topic")
    assert run_once(store, STEPS) == "a-topic publish: ok -> published"
    assert run_once(store, STEPS).startswith("nothing to run")
    assert not store.approve("a-topic")


def test_reject_sends_the_topic_back_to_produced(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _to_review(store)
    assert store.approve("a-topic") and store.reject("a-topic", "0:23 a third leg")
    assert _state(store) == "produced" and not store.reject("a-topic", "again")
    assert store.steps()[-1]["result"] == "0:23 a third leg" and not store.topics()[0]["approved"]
    assert run_once(store, STEPS) == "a-topic review: ok -> awaiting_review"


def test_the_budget_stops_further_steps_that_day(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.add("a-topic")
    store.add("b-topic")
    assert run_once(store, STEPS, budget={"research": 1}).startswith("a-topic research")
    assert run_once(store, STEPS, budget={"research": 1}).startswith("nothing to run")
    assert run_once(_store(tmp_path, "2026-01-02"), STEPS, budget={"research": 1}).startswith("b-topic research")
