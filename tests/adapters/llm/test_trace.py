import json as _json
from pathlib import Path

import pytest

from nonsensical_studio.adapters.llm.trace import traced


def test_every_model_call_is_traced_even_when_it_fails(tmp_path: Path) -> None:
    log = tmp_path / "traces.jsonl"
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    assert traced("still_judge", "m", f"look at {img}", [], lambda: {"issues": []}, log) == {"issues": []}
    with pytest.raises(ValueError):
        traced("era", "m", "p", [], lambda: (_ for _ in ()).throw(ValueError("no JSON")), log)
    spans = [_json.loads(x) for x in log.read_text().splitlines()]
    assert [s["kind"] for s in spans] == ["still_judge", "era"] and spans[0]["images"][0]["sha"]
    assert spans[0]["ok"] and not spans[1]["ok"] and "no JSON" in spans[1]["error"]


def test_a_span_keeps_the_stages_of_its_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nonsensical_studio.adapters.llm import llm

    log = tmp_path / "traces.jsonl"
    monkeypatch.setattr(llm, "TIMING", {"load": 4.1, "eval": 2.0})
    traced("traits", "m", "p", [], lambda: {}, log)
    assert _json.loads(log.read_text())["stages"] == {"load": 4.1, "eval": 2.0}


def test_the_runner_takes_the_trace_ids_of_its_step(tmp_path: Path) -> None:
    from nonsensical_studio.adapters.llm.trace import step_traces

    step_traces()
    traced("traits", "m", "p", [], lambda: {}, tmp_path / "t.jsonl")
    assert len(step_traces()) == 1 and step_traces() == []


def test_a_step_counts_the_minutes_of_its_model_calls_once(tmp_path: Path) -> None:
    from nonsensical_studio.adapters.llm.trace import step_minutes
    from nonsensical_studio.adapters.project.timed import Timed

    step_minutes()
    assert step_minutes() is None
    traced("think", "m", "p", [], lambda: {}, tmp_path / "traces.jsonl")
    Timed(
        lambda: traced("judge", "m", "p", [], lambda: {}, tmp_path / "traces.jsonl"), "editor", tmp_path / "t.jsonl"
    )()
    from nonsensical_studio.adapters.llm import trace

    assert len(trace.SECONDS) == 2  # the span inside the timed call is part of it
    assert step_minutes() == 0.0 and step_minutes() is None
