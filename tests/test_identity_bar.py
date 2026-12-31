import json
from pathlib import Path

import pytest

from nonsensical_studio import main


def test_the_identity_bar_is_fitted_on_human_labels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    (tmp_path / "still_labels").mkdir()
    labels = {"a": "same_subject", "b": "other_subject", "c": "period_wrong", "d": "good", "e": "same_subject"}
    for sha in labels:
        (tmp_path / "still_labels" / f"{sha}.png").write_bytes(b"")
    rows = [{"sha": sha, "category": c, "by": "human"} for sha, c in labels.items()]
    (tmp_path / "still_labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    anchors = [tmp_path / "near.png", tmp_path / "far.png"]
    anchors[0].write_bytes(b"near"), anchors[1].write_bytes(b"far")
    likeness, calls = {"a": 0.9, "b": 0.6, "e": 0.86}, []

    def fake(subject: str, anchor: Path, stills: list[Path]) -> dict[Path, float | None]:
        calls.append(sorted(p.stem for p in stills))
        return {p: likeness[p.stem] - (0.1 if anchor.stem == "far" else 0.0) for p in stills}

    monkeypatch.setattr("nonsensical_studio.adapters.stills.still_identity.still_identity", fake)
    assert main._identity_bar(tmp_path, "subject", anchors, 0.78) == 0.73  # good and wrong_subject are not read
    assert capsys.readouterr().out == "identity bar 0.73 from 2 same and 1 other labels\n"
    assert calls == [["a", "b", "e"], ["a", "b", "e"]]
    assert main._identity_bar(tmp_path, "subject", anchors, 0.78) == 0.73 and len(calls) == 2  # cached
    assert main._identity_bar(tmp_path, "subject", [], 0.78) == 0.78
