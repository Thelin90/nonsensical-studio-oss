from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.project.fs_project import FsProject
from nonsensical_studio.application.animation.eval_gate import eval_gate, report


class NeverScore:
    def score(self, clip: Path, still: Path) -> Any:
        raise AssertionError(f"scored {clip.name} although its still is gone")


def test_a_labelled_take_whose_still_is_gone_is_skipped(tmp_path: Path) -> None:
    repo = FsProject.scaffold(tmp_path / "p")
    clip = repo.root / "takes" / "14" / "abc-seed1.mp4"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"")
    repo.append_take_event({"event": "take", "clip": str(clip), "shot": 14})
    repo.append_take_event({"event": "label", "clip": str(clip), "shot": 14, "category": "frozen"})
    results, _ = eval_gate([repo], lambda _: NeverScore(), lambda _: None)  # type: ignore[arg-type, return-value]
    assert results == []


def test_the_people_check_is_measured_on_intruder_labels_and_never_blocks() -> None:
    found = [{"at": 1.0, "what": "a person appears"}]
    rows = [{"clip": "a", "project": "p", "shot": 1, "label": "intruder", "people": found,
             "judge": {"passed": False}},
            {"clip": "b", "project": "p", "shot": 1, "label": "good", "people": []}]  # fmt: skip
    text, green = report(rows)
    assert green and "People check (report only): flags 1 of 1 `intruder` takes, 0 of 1 good takes." in text
