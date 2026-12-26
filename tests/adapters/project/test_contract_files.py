import json
from pathlib import Path

import pytest

from nonsensical_studio.adapters.project.contract_files import (
    append_jsonl,
    read_era,
    read_jsonl,
    read_subject,
    read_yaml_rows,
)
from nonsensical_studio.domain.project.contract import ContractError
from nonsensical_studio.models.animation.contracts import TakeEvent
from nonsensical_studio.models.llm.contracts import Lesson

PICK = {"event": "pick", "clip": "takes/01/a-seed1.mp4", "shot": 1}


def test_jsonl_round_trip_and_bad_lines(tmp_path: Path) -> None:
    path = tmp_path / "takes" / "manifest.jsonl"
    assert read_jsonl(path, TakeEvent) == []
    append_jsonl(path, [PICK], TakeEvent)
    assert read_jsonl(path, TakeEvent) == [PICK]
    with pytest.raises(ContractError, match="field shot"):
        append_jsonl(path, [PICK | {"shot": "one"}], TakeEvent)
    assert len(path.read_text().splitlines()) == 1  # nothing written
    path.write_text(path.read_text() + "{not json\n")
    with pytest.raises(ContractError, match="line 2: not JSON"):
        read_jsonl(path, TakeEvent)


def test_yaml_era_and_subject(tmp_path: Path) -> None:
    lessons = tmp_path / "lessons.yaml"
    lessons.write_text("- id: thinker-calm\n  rule: Keep it calm.\n  roles: [thinker]\n  tags: []\n")
    assert read_yaml_rows(lessons, Lesson)[0]["id"] == "thinker-calm"
    era = tmp_path / "era.json"
    era.write_text(json.dumps({"topic": "t", "events": [{"id": "e1", "fact": "f", "sources": []}], "lines": {}}))
    assert read_era(era)["topic"] == "t"
    era.write_text(json.dumps({"events": [{"fact": "f"}]}))
    with pytest.raises(ContractError, match="era.json events row 1 field id"):
        read_era(era)
    assert read_subject(tmp_path / "subject.yaml") == {}
    (tmp_path / "subject.yaml").write_text("must: [a short tail]\nidentity_threshold: 0.7\n")
    assert read_subject(tmp_path / "subject.yaml")["must"] == ["a short tail"]
