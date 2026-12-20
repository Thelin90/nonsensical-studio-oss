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
