"""A project folder on disk: reads its text inputs and writes its media and take log."""

import json
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.project.contract_files import append_jsonl, read_jsonl
from nonsensical_studio.models.render.timeline import Timeline
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def animate_spec(shots: dict[str, Any], where: str) -> dict[int, Any]:
    """animate.json by shot number, once every shot meets its contract (models/animation/contracts.py)."""
    from nonsensical_studio.domain.project.contract import ContractError, checked
    from nonsensical_studio.models.animation.contracts import AnimateShot

    if not isinstance(shots, dict) or not all(str(k).isdigit() for k in shots):
        raise ContractError(f"{where}: expected an object keyed by shot number")
    rows = [{"prompt": v} if isinstance(v, str) else v for v in shots.values()]
    checked([r | {"shot": int(k)} if isinstance(r, dict) else r for k, r in zip(shots, rows, strict=True)],
            AnimateShot, where)  # fmt: skip
    return {int(k): v for k, v in shots.items()}


class FsProject:
    """One short as a folder: projects/<name>/ with plain text inputs and media outputs.

    Inputs:  narration.txt, prompts.txt (one prompt per sentence), hook.txt (title lines), fixes.json
    Outputs: shots/NN.png, tries/NN-SEED.png, voice/narration.wav, music/bed.wav, words.json, timeline.json,
             build/, short.mp4, thumbnail.png
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    @staticmethod
    def scaffold(root: Path) -> "FsProject":
        for sub in ("shots", "tries", "voice"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        for name in ("narration.txt", "prompts.txt", "hook.txt"):
            (root / name).touch()
        fixes = root / "fixes.json"
        if not fixes.exists():
            fixes.write_text("{}\n")
        return FsProject(root)

    def _lines(self, name: str) -> list[str]:
        path = self.root / name
        return [line.strip() for line in path.read_text().splitlines() if line.strip()] if path.exists() else []

    def load_script(self) -> Script:
        return Script(
            narration=(self.root / "narration.txt").read_text().strip(),
            prompts=self._lines("prompts.txt"),
            hook_lines=self._lines("hook.txt"),
        )

    def caption_fixes(self) -> dict[str, str]:
        path = self.root / "fixes.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def shot_path(self, index: int) -> Path:
        return self.root / "shots" / f"{index:02d}.png"

    def try_path(self, index: int, seed: int) -> Path:
        return self.root / "tries" / f"{index:02d}-{seed}.png"

    def edit_path(self, index: int, kind: str) -> Path:
        return self.root / "edits" / f"{index:02d}-{kind}.png"

    def voice_path(self) -> Path:
        return self.root / "voice" / "narration.wav"

    def music_path(self) -> Path:
        return self.root / "music" / "bed.wav"

    def save_words(self, words: list[Word]) -> None:
        (self.root / "words.json").write_text(json.dumps([asdict(w) for w in words], indent=0))

    def load_words(self) -> list[Word]:
        raw = json.loads((self.root / "words.json").read_text())
        # older projects stored {"w", "s", "e"}
        return [Word(r.get("text", r.get("w")), r.get("start", r.get("s")), r.get("end", r.get("e"))) for r in raw]

    def save_timeline(self, timeline: Timeline) -> None:
        (self.root / "timeline.json").write_text(json.dumps(_plain(asdict(timeline)), indent=1))

    def work_dir(self) -> Path:
        return self.root / "build"

    def video_path(self) -> Path:
        return self.root / "short.mp4"

    def animated_video_path(self) -> Path:
        return self.root / "short-animated.mp4"

    def clip_path(self, index: int) -> Path:
        return self.root / "clips" / f"{index:02d}.mp4"

    def take_path(self, index: int, key: str, seed: int) -> Path:
        path = self.root / "takes" / f"{index:02d}" / f"{key}-seed{seed}.mp4"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def append_take_event(self, event: dict[str, Any]) -> None:
        """takes/manifest.jsonl is append-only: nothing about a take is ever overwritten or deleted."""
        from nonsensical_studio.models.animation.contracts import TakeEvent

        append_jsonl(self.root / "takes" / "manifest.jsonl", [_plain(event)], TakeEvent)

    def take_events(self) -> list[dict[str, Any]]:
        from nonsensical_studio.models.animation.contracts import TakeEvent

        return read_jsonl(self.root / "takes" / "manifest.jsonl", TakeEvent)

    def _animate_json(self) -> dict[int, Any]:
        path = self.root / "animate.json"
        return animate_spec(json.loads(path.read_text()), str(path)) if path.exists() else {}

    def animation_prompts(self) -> dict[int, str]:
        """animate.json: {"1": "what moves in shot 1"} or {"1": {"prompt": ..., "checks": [...]}}"""
        return {k: v if isinstance(v, str) else v["prompt"] for k, v in self._animate_json().items()}

    def animation_checks(self) -> dict[int, list[str]]:
        """Per-shot yes/no questions (written by the thinker) the judge must answer as expected."""
        return {k: v.get("checks", []) for k, v in self._animate_json().items() if isinstance(v, dict)}

    def intentional_stills(self) -> set[int]:
        """Shots animate.json marks {"intentional_still": true}: allowed to play as a still in the animated cut."""
        return {k for k, v in self._animate_json().items() if isinstance(v, dict) and v.get("intentional_still")}

    def animation_gates(self) -> dict[int, dict[str, float]]:
        """Per-shot gate limits ("gate" in animate.json) for small, precise actions (see
        domain/animation/clip_quality.py)."""
        return {k: v["gate"] for k, v in self._animate_json().items() if isinstance(v, dict) and v.get("gate")}

    def thumbnail_path(self) -> Path:
        return self.root / "thumbnail.png"
