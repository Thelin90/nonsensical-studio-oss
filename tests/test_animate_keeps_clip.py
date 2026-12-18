from pathlib import Path

from application.animate_shots import animate_shots
from fakes import FakeRepo
from models.clip_score import ClipScore
from test_application import SCRIPT


class _Wan:
    def animate(self, still: Path, prompt: str, seed: int, out: Path, frames: int) -> None:
        out.write_bytes(f"take {seed}".encode())


class _HeadEverywhere:
    def score(self, clip: Path, still: Path) -> ClipScore:
        return ClipScore(regrowth=0.0, head=0.9, motion=1.0, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=2.0)


class _Repo(FakeRepo):
    def animation_prompts(self) -> dict[int, str]:
        return {1: "the figure stands still"}


def test_failed_run_keeps_the_picked_clip(tmp_path: Path) -> None:
    repo = _Repo(tmp_path, SCRIPT, [])
    repo.clip_path(1).write_bytes(b"the owner's pick")
    report = animate_shots(repo, _Wan(), _HeadEverywhere(), shots=[1], candidates=2)
    assert repo.clip_path(1).read_bytes() == b"the owner's pick"
    assert report[-1] == "shot 01: no usable take, keeps the current clip"


def test_gate_limits_let_a_small_precise_action_through() -> None:
    from domain.clip_quality import problems

    drop = ClipScore(regrowth=0.0, head=0.43, motion=0.04, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=0.19)
    assert len(problems(drop)) == 3  # head, barely moves, nothing really moves
    assert problems(drop, {"min_motion": 0.02, "min_peak_motion": 0.15, "max_head": 0.5}) == []


def test_gate_limits_let_a_subject_run_at_the_camera() -> None:
    from domain.clip_quality import problems

    run = ClipScore(
        regrowth=0.007, head=0.1, motion=0.5, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=1.0, grow=8.5
    )
    assert len(problems(run)) == 2  # red shapes (a brown dog's tongue), grew 8.5x (it comes closer)
    assert problems(run, {"max_grow": 12.0, "max_regrowth": 0.05}) == []


def test_gate_fails_a_take_that_repaints_the_still() -> None:
    from domain.clip_quality import problems

    ok = dict(regrowth=0.0, head=0.1, motion=1.0, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=2.0)
    assert problems(ClipScore(**ok, restyle=5.8)) == []
    assert any("repainted" in p for p in problems(ClipScore(**ok, restyle=30.4)))
