import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from nonsensical_studio.adapters.machine.store import SqliteMachine
from nonsensical_studio.application.animation.label_take import label_take
from nonsensical_studio.application.machine.produce import produce, production_steps, review_queue
from nonsensical_studio.application.machine.run_machine import run_once
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word
from tests.fakes import Calls, FakeRepo, fake_duration


def _later(*paths: Path) -> None:
    """Make these files newer than every other, as a later edit would."""
    t = max(p.stat().st_mtime for p in paths) + 10
    for p in paths:
        os.utime(p, (t, t))


@pytest.fixture
def repo(tmp_path: Path, script: Script, words: list[Word]) -> FakeRepo:
    for name in ("narration.txt", "prompts.txt", "hook.txt"):
        (tmp_path / name).write_text(name)
    return FakeRepo(tmp_path, script, words)


def _make(repo: FakeRepo, calls: Calls, agent: list[list[int]] | None = None) -> list[int]:
    """produce with fakes; `agent` lists each agent run's open shots, and an empty list kills the run."""

    def write(*paths: Path) -> None:
        for p in paths:
            p.write_text("x")

    def run(shots: list[int]) -> list[int]:
        calls.append(f"agent {shots}")
        if not agent:
            raise KeyboardInterrupt  # killed: the report is written only at the end
        left = agent.pop(0)
        (repo.root / "open.md").write_text("# open\n\n" + "".join(f"- shot {s:02d}: gave up\n" for s in left))
        return left

    return produce(repo, lambda: calls.append("voice") or write(repo.voice_path()),
                   lambda: calls.append("stills") or write(*(repo.shot_path(i) for i in (1, 2, 3))),
                   lambda: calls.append("render") or write(repo.animated_video_path()),
                   lambda: calls.append("thumbnail") or write(repo.thumbnail_path()),
                   run, repo.root / "open.md")  # fmt: skip


def test_a_killed_produce_resumes_without_repeating_voice_or_stills(repo: FakeRepo, calls: Calls) -> None:
    with pytest.raises(KeyboardInterrupt):
        _make(repo, calls)
    assert calls == ["voice", "stills", "agent []"]
    calls.clear()
    assert _make(repo, calls, [[]]) == []
    assert calls == ["agent []", "render", "thumbnail"]
    calls.clear()
    assert _make(repo, calls, []) == [] and calls == []  # all fresh: nothing runs


def test_one_reworded_line_redraws_only_its_still(repo: FakeRepo, calls: Calls) -> None:
    _make(repo, calls, [[]])
    repo.script = replace(repo.script, prompts=["town", "geese flee", "geese win"])
    _later(repo.root / "prompts.txt")
    calls.clear()
    _make(repo, calls, [])
    assert calls[0] == "stills" and [p.name.split("-")[0] for p in repo.root.glob("shot*-*.png")] == ["shot02"]


def test_a_kept_shot_is_never_redrawn(repo: FakeRepo, calls: Calls, capsys: pytest.CaptureFixture[str]) -> None:
    _make(repo, calls, [[]])
    (repo.root / "animate.json").write_text(json.dumps({"2": {"prompt": "geese run", "keep": ["motion"]}}))
    repo.script = replace(repo.script, prompts=["town", "geese flee", "geese win"])
    calls.clear()
    _make(repo, calls, [])
    assert "stills" not in calls and "shot 02: its line changed, the owner kept it" in capsys.readouterr().out


def test_a_project_with_no_records_redraws_nothing(repo: FakeRepo, calls: Calls) -> None:
    for i in (1, 2, 3):
        repo.shot_path(i).write_text("an older still")
    _later(*(repo.shot_path(i) for i in (1, 2, 3)))
    _make(repo, calls, [[]])
    assert "stills" not in calls and repo.shot_path(2).with_suffix(".prompt").exists()


def test_open_shots_keep_the_topic_in_produced_until_the_attempts_run_out(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db", now=lambda: "2026-01-01T09:00:00")
    store.add("a-topic")
    ok = {"research": lambda t: "ok", "script": lambda t: "ok"}
    steps = ok | production_steps(lambda t: [2], tmp_path / "queue.md")
    budget = {"research": 9, "script": 9, "produce": 9, "review": 9}
    for _ in range(3):
        run_once(store, steps, budget=budget)
    assert store.steps()[-1]["result"] == "open shots [2]" and store.topics()[0]["state"] == "produced"
    assert run_once(store, steps, budget=budget).endswith("open shots [2] -> produced")
    run_once(store, steps, budget=budget)
    assert run_once(store, steps, budget=budget).endswith("-> failed")
    store.add("b-topic")
    steps |= production_steps(lambda t: [], tmp_path / "queue.md")
    for _ in range(4):
        last = run_once(store, steps, budget=budget)
    assert last.endswith(f"queued in {tmp_path / 'queue.md'} -> awaiting_review")


def test_a_reject_note_becomes_a_human_label_and_requeues_that_shot(repo: FakeRepo, calls: Calls,
                                                                    tmp_path: Path) -> None:  # fmt: skip
    for shot in (1, 2, 3):
        repo.append_take_event({"event": "take", "clip": f"takes/{shot}.mp4", "shot": shot, "seed": 1})
        repo.append_take_event({"event": "pick", "clip": f"takes/{shot}.mp4", "shot": shot})
    _make(repo, calls, [[]])
    store = SqliteMachine(tmp_path / "machine.db")
    store.add("a-topic")
    for old, new in [("idea", "researched"), ("researched", "scripted"), ("scripted", "produced"),
                     ("produced", "awaiting_review")]:  # fmt: skip
        store.finish(store.start("a-topic", "x"), "a-topic", old, new)
    shot = repo.load_words()[-1].start  # the last word is on screen in the last shot
    assert label_take(repo, f"0:{shot:04.1f} a third leg", "limb_loss", fake_duration).startswith("shot 03")
    assert repo.events[-1] | {"clip": ""} == {"event": "label", "clip": "", "shot": 3, "category": "limb_loss",
                                              "note": f"0:{shot:04.1f} a third leg", "by": "human"}  # fmt: skip
    assert store.reject("a-topic", "0:05 a third leg") and store.topics()[0]["state"] == "produced"
    calls.clear()
    _make(repo, calls, [[]])
    assert calls[0] == "agent [3]"


def test_the_review_queue_lists_each_short_awaiting_the_owner(tmp_path: Path) -> None:
    store = SqliteMachine(tmp_path / "machine.db")
    for topic, state in [("waiting", "awaiting_review"), ("approved", "awaiting_review"), ("making", "produced")]:
        store.add(topic)
        store.db.execute("UPDATE topics SET state = ? WHERE topic = ?", (state, topic))
    store.approve("approved")
    store.reject("waiting", "0:05 a third leg")
    store.db.execute("UPDATE topics SET state = 'awaiting_review' WHERE topic = 'waiting'")
    text = review_queue(store, lambda t: Path(f"projects/{t}/short-animated.mp4"))
    assert "- waiting: projects/waiting/short-animated.mp4\n  - check again: 0:05 a third leg\n" in text
    assert "just reject waiting" in text and "approved" not in text and "making" not in text
