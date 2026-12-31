import json
from pathlib import Path

from nonsensical_studio.application.stills.pose_bank import pose_anchors, pose_bank, stale


class FakeEditor:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, str, int, tuple[Path, ...]]] = []

    def edit(self, image: Path, instruction: str, seed: int, out: Path, references: tuple[Path, ...] = ()) -> None:
        self.calls.append((image, instruction, seed, references))
        out.write_text(f"seed {seed}")


def project(tmp_path: Path, real: list[str]) -> Path:
    (tmp_path / "refs" / "real").mkdir(parents=True)
    for name in real:
        (tmp_path / "refs" / "real" / name).write_text("photo")
    (tmp_path / "refs" / "subject-shot-01-crop.png").write_text("crop")
    return tmp_path


def lines(root: Path) -> list[dict]:
    return [json.loads(x) for x in (root / "refs" / "poses.jsonl").read_text().splitlines()]


def bank(root: Path, editor: FakeEditor, likeness=0.8, others=(0.73,), faults=(), near=(), poses=(), must=()):
    crop = root / "refs" / "subject-shot-01-crop.png"
    return pose_bank(root, editor, crop, [*must], lambda p: likeness, [*others], lambda p: [*faults], lambda p: [*near],
                     poses)  # fmt: skip


def test_a_real_picture_gives_the_pose_and_the_crop_the_subject(tmp_path):
    root, editor = project(tmp_path, ["standing.jpg", "notes.txt"]), FakeEditor()
    rows = bank(root, editor, must=["a short tail"])
    image, text, seed, refs = editor.calls[0]
    assert (image, seed, refs) == (
        root / "refs" / "real" / "standing.jpg",
        1,
        (root / "refs" / "subject-shot-01-crop.png",),
    )
    assert "second image in the exact pose" in text and "a short tail" in text
    assert len(editor.calls) == 1  # accepted on the first seed
    assert rows == lines(root)
    assert rows[0]["source"] == "refs/real/standing.jpg" and rows[0]["bar"] == 0.73 and rows[0]["accepted"]
    assert pose_anchors(root) == [root / "refs" / "pose-standing.png"]


def test_below_the_bar_every_seed_is_tried_and_none_joins(tmp_path):
    root = project(tmp_path, ["held.png"])
    rows = bank(root, FakeEditor(), likeness=0.64)
    assert [r["seed"] for r in rows] == [1, 2, 3] and not any(r["accepted"] for r in rows)
    assert "below 0.73" in rows[-1]["why"]
    assert pose_anchors(root) == []


def test_a_failed_trait_check_keeps_a_close_pose_out(tmp_path):
    root = project(tmp_path, ["held.png"])
    rows = bank(root, FakeEditor(), likeness=0.9, faults=["missing a short tail"])
    assert rows[-1]["why"] == "missing a short tail" and pose_anchors(root) == []


def test_an_other_individual_as_close_to_the_pose_keeps_it_out(tmp_path):
    root = project(tmp_path, ["held.png"])
    rows = bank(root, FakeEditor(), near=[0.85, 0.4])
    assert rows[-1]["near"] == 0.85 and "0.85 against this pose" in rows[-1]["why"] and pose_anchors(root) == []


def test_without_a_measured_other_individual_nothing_is_edited_or_accepted(tmp_path):
    root, editor = project(tmp_path, ["held.png"]), FakeEditor()
    rows = bank(root, editor, likeness=0.99, others=())
    assert editor.calls == [] and not rows[0]["accepted"] and "no labelled other individual" in rows[0]["why"]
    assert pose_anchors(root) == []


def test_pose_words_draw_from_the_crop_alone_when_there_are_no_real_pictures(tmp_path):
    root, editor = project(tmp_path, []), FakeEditor()
    bank(root, editor, poses=("Standing on a crate",))
    image, text, _, refs = editor.calls[0]
    assert (image, refs) == (
        root / "refs" / "subject-shot-01-crop.png",
        (),
    ) and "first image Standing on a crate" in text
    assert pose_anchors(root) == [root / "refs" / "pose-standing-on-a-crate.png"]


def test_the_bank_is_stale_until_built_and_again_when_an_input_changes(tmp_path):
    import os

    root = project(tmp_path, ["held.png"])
    photo = root / "refs" / "real" / "held.png"
    assert stale(root, [photo])
    bank(root, FakeEditor())
    log = root / "refs" / "poses.jsonl"
    os.utime(photo, (log.stat().st_mtime - 10,) * 2)
    assert not stale(root, [photo, root / "missing.png"])
    os.utime(photo, (log.stat().st_mtime + 10,) * 2)
    assert stale(root, [photo])
