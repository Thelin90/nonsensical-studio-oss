import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from nonsensical_studio.adapters.animation import wan_animator
from nonsensical_studio.adapters.animation.wan_animator import WanAnimator, frames_at, worker_profile
from nonsensical_studio.config import ANIMATE_PROFILES

PROFILE = {"phases": {"load": 30.0}, "steps": [200.0, 190.0], "memory": {"swap_peak_gb": 4.0}}


def test_a14b_frames_keep_the_clip_length_at_16_fps() -> None:
    assert frames_at(121, 16) == 81 and frames_at(49, 16) == 33 and frames_at(121, 24) == 121


def test_worker_profile_reads_the_last_profile_line() -> None:
    assert worker_profile(f"loading\n{json.dumps({'profile': PROFILE})}\n") == PROFILE
    assert worker_profile("no profile\n") == {} and worker_profile('{"profile": broken') == {}


def test_one_expert_is_off_by_default_and_on_in_its_own_profile() -> None:
    assert not any(p.get("one_expert") for name, p in ANIMATE_PROFILES.items() if name != "a14b-576-1x")
    one = ANIMATE_PROFILES["a14b-576-1x"]
    assert (
        one["one_expert"] is True
        and {k: v for k, v in one.items() if k != "one_expert"} == ANIMATE_PROFILES["a14b-576"]
    )


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Fake worker and ffmpeg: writes the last path argument and prints a profile line."""
    cmds: list[list[str]] = []

    def run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        cmds.append(cmd)
        out = Path(cmd[-1]) if cmd[0] == "ffmpeg" else Path(next(a for a in cmd if a.endswith(".mp4")))
        out.write_bytes(b"mp4")
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"profile": PROFILE}) + "\n", "")

    monkeypatch.setattr(wan_animator.subprocess, "run", run)
    return cmds


@pytest.mark.parametrize("one_expert", [False, True])
def test_a14b_passes_one_expert_and_logs_the_profile(worker: list[list[str]], tmp_path: Path, one_expert: bool) -> None:
    log = tmp_path / "wan_profile.jsonl"
    wan = WanAnimator(4, 576, 1024, 1.0, 0.0, "a14b", 16, one_expert=one_expert, profiles=log)
    wan.animate(tmp_path / "01.png", "an animal runs", 1, tmp_path / "take.mp4", 121)
    assert ("--one-expert" in worker[0]) is one_expert and worker[1][0] == "ffmpeg"
    entry = json.loads(log.read_text())
    assert entry["tag"] == "a14b-4step-576x1024" + ("-1x" if one_expert else "") and entry["ok"]
    assert entry["steps"] == PROFILE["steps"] and set(entry["phases"]) == {"load", "upscale_interpolate"}


def test_a_failed_take_still_logs_its_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def oom(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, json.dumps({"profile": {**PROFILE, "error": "MPS OOM"}}), "OOM")

    monkeypatch.setattr(wan_animator.subprocess, "run", oom)
    log = tmp_path / "wan_profile.jsonl"
    with pytest.raises(RuntimeError):
        WanAnimator(profiles=log).animate(tmp_path / "01.png", "an animal", 1, tmp_path / "take.mp4", 49)
    entry = json.loads(log.read_text())
    assert entry["ok"] is False and entry["error"] == "MPS OOM"
