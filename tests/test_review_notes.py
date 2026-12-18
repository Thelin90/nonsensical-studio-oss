import json
from pathlib import Path

from adapters.lineup_project import LineupProject
from application.compare_shorts import lineup_of, notes, review, version_file


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "p"
    (project / "takes" / "01").mkdir(parents=True)
    (project / "clips").mkdir()
    for name in ("a", "b"):
        (project / "takes" / "01" / f"{name}-seed1.mp4").write_bytes(name.encode())
    (project / "clips" / "01.mp4").write_bytes(b"b")
    take = str(project / "takes" / "01" / "a-seed1.mp4")
    events = [{"event": "take", "clip": take, "shot": 1}, {"event": "pick", "clip": take, "shot": 1}]
    (project / "takes" / "manifest.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    return project


def test_versions_render_from_their_own_takes(tmp_path: Path) -> None:
    project = _project(tmp_path)
    assert lineup_of(project, "v1") == {1: "p/takes/01/a-seed1.mp4"} == lineup_of(project, "harness")
    out = version_file(project, "v1", lineup_of(project, "v1"))
    assert out.parent == project / "build" / "versions" and out.name.startswith("v1-")
    view = LineupProject(project, lineup_of(project, "v1"), out)
    assert view.clip_path(1) == project / "takes" / "01" / "a-seed1.mp4" and not view.clip_path(2).exists()
    assert view.animated_video_path() == out


def test_a_timed_note_labels_the_take_on_screen(tmp_path: Path) -> None:
    project = _project(tmp_path)
    shot = {"shot": 1, "take": "p/takes/01/a-seed1.mp4", "how": "exact"}
    event = review(project, Path("versions/v1-abc.mp4"), 2.5, shot, "the wing drops", "shape_change")
    assert event["note"] == "0:02 the wing drops" and event["at"] == 2.5 and event["render"] == "versions/v1-abc.mp4"
    assert notes(project)[-1]["take"] == "p/takes/01/a-seed1.mp4" and notes(project)[-1]["category"] == "shape_change"
