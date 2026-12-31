import json
from pathlib import Path

import pytest

from nonsensical_studio import main


def test_the_identity_bar_is_fitted_on_human_labels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    (tmp_path / "still_labels").mkdir()
    labels = {"a": "same_subject", "b": "other_subject", "c": "period_wrong", "d": "good"}
    for sha in labels:
        (tmp_path / "still_labels" / f"{sha}.png").write_bytes(b"")
    rows = [{"sha": sha, "category": c, "by": "human"} for sha, c in labels.items()]
    (tmp_path / "still_labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    likeness = {"a": 0.9, "b": 0.6, "c": 0.1, "d": 0.86}

    def fake(subject: str, anchor: Path, stills: list[Path]) -> dict[Path, float | None]:
        return {p: likeness[p.stem] - (0.1 if anchor.stem == "far" else 0.0) for p in stills}

    monkeypatch.setattr("nonsensical_studio.adapters.stills.still_identity.still_identity", fake)
    assert main._identity_bar(tmp_path, "subject", [Path("near.png"), Path("far.png")], 0.78) == 0.73
    assert capsys.readouterr().out == "identity bar 0.73 from 2 same and 1 other labels\n"
    assert main._identity_bar(tmp_path, "subject", [], 0.78) == 0.78
