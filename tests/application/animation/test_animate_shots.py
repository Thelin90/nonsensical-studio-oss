from pathlib import Path

from nonsensical_studio.application.animation.animate_shots import animate_shots
from nonsensical_studio.models.animation.clip_score import ClipScore
from nonsensical_studio.models.animation.verdict import Verdict
from nonsensical_studio.models.script.script import Script
from tests.fakes import FakeRepo


class _Wan:
    def animate(self, still: Path, prompt: str, seed: int, out: Path, frames: int) -> None:
        out.write_bytes(f"take {seed}".encode())


class _HeadEverywhere:
    def score(self, clip: Path, still: Path) -> ClipScore:
        return ClipScore(regrowth=0.0, head=0.9, motion=1.0, drift=0.9, aesthetic=6.0, sharpness=1.0, peak_motion=2.0)


class _Repo(FakeRepo):
    def animation_prompts(self) -> dict[int, str]:
        return {1: "the figure stands still"}


def test_failed_run_keeps_the_picked_clip(tmp_path: Path, script: Script) -> None:
    repo = _Repo(tmp_path, script, [])
    repo.clip_path(1).write_bytes(b"the owner's pick")
    report = animate_shots(repo, _Wan(), _HeadEverywhere(), shots=[1], candidates=2)
    assert repo.clip_path(1).read_bytes() == b"the owner's pick"
    assert report[-1] == "shot 01: no usable take, keeps the current clip"


class _Clean:
    def score(self, clip: Path, still: Path) -> ClipScore:
        seed = int(clip.read_bytes().split()[-1])
        return ClipScore(regrowth=0.0, head=0.0, motion=1.0, drift=0.9, aesthetic=5.0 + seed, sharpness=1.0)


class _Judge:
    version = "test"

    def __init__(self) -> None:
        self.seen: list[str] = []

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict:
        self.seen.append(clip.name)
        return Verdict(True, [], "")


def test_judge_looks_at_the_best_take_first_and_stops_when_it_passes(tmp_path: Path, script: Script) -> None:
    repo, judge = _Repo(tmp_path, script, []), _Judge()
    animate_shots(repo, _Wan(), _Clean(), shots=[1], candidates=3, judge=judge)
    assert len(judge.seen) == 1 and judge.seen[0].endswith("-3.mp4")
    assert repo.clip_path(1).read_bytes() == b"take 3"


def test_the_people_check_reports_and_never_blocks(tmp_path: Path, script: Script) -> None:
    repo = _Repo(tmp_path, script, [])
    person = [0.6, 0.3, 0.3, 0.5, 0.9]
    walk_in = {"times": [0.0, 1.0, 2.0], "still": [], "frames": [[], [person], [person]]}
    report = animate_shots(repo, _Wan(), _Clean(), shots=[1], candidates=1, people=lambda clip, still: walk_in)
    assert report[0].endswith("report only, 1.0 s a person appears who is not in the still (1 people, still 0)")
    assert repo.clip_path(1).exists() and repo.events[0]["people"][0]["at"] == 1.0
