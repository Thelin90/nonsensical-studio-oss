from pathlib import Path

import pytest

from nonsensical_studio.adapters.publish.folder import publish_to_folder


def test_copies_the_short_thumbnail_and_upload_notes(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "a-topic"
    project.mkdir(parents=True)
    for name in ("short.mp4", "short-animated.mp4", "thumbnail.png", "upload.md"):
        (project / name).write_text(name)
    publish_to_folder(project, tmp_path / "exports")
    publish_to_folder(project, tmp_path / "exports")  # idempotent
    out = tmp_path / "exports" / "a-topic"
    assert sorted(p.name for p in out.iterdir()) == ["short-animated.mp4", "thumbnail.png", "upload.md"]


def test_needs_a_rendered_short(tmp_path: Path) -> None:
    (tmp_path / "a-topic").mkdir()
    with pytest.raises(FileNotFoundError, match="render it first"):
        publish_to_folder(tmp_path / "a-topic", tmp_path / "exports")


def test_writes_a_preview_gif_when_given_a_previewer(tmp_path: Path) -> None:
    project = tmp_path / "a-topic"
    project.mkdir()
    (project / "short.mp4").write_text("video")
    publish_to_folder(project, tmp_path / "exports", lambda video, out: out.write_text(video.name))
    assert (tmp_path / "exports" / "a-topic" / "preview.gif").read_text() == "short.mp4"
