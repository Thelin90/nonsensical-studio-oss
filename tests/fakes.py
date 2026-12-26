"""In-memory adapters: let tests run the use cases without models, ffmpeg or the file system."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.models.render.timeline import Timeline
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word


def words_from(text: str, step: float = 0.5) -> list[Word]:
    """Word timings for a text, one word every `step` seconds."""
    return [Word(t, i * step, i * step + step * 0.8) for i, t in enumerate(text.split())]


class Calls(list[str]):
    """What the fakes were asked to do, in order."""


class FakeRepo:
    def __init__(self, root: Path, script: Script, words: list[Word]) -> None:
        self.root, self.script, self.words = root, script, words
        self.timeline: Timeline | None = None
        self.events: list[dict[str, Any]] = []

    def load_script(self) -> Script:
        return self.script

    def caption_fixes(self) -> dict[str, str]:
        return {}

    def shot_path(self, index: int) -> Path:
        return self.root / f"shot{index:02d}.png"

    def try_path(self, index: int, seed: int) -> Path:
        return self.root / f"try{index:02d}-{seed}.png"

    def edit_path(self, index: int, kind: str) -> Path:
        return self.root / f"edit{index:02d}-{kind}.png"

    def voice_path(self) -> Path:
        return self.root / "voice.wav"

    def music_path(self) -> Path:
        return self.root / "bed.wav"

    def save_words(self, words: list[Word]) -> None:
        self.words = words

    def load_words(self) -> list[Word]:
        return self.words

    def save_timeline(self, timeline: Timeline) -> None:
        self.timeline = timeline

    def work_dir(self) -> Path:
        return self.root

    def video_path(self) -> Path:
        return self.root / "short.mp4"

    def animated_video_path(self) -> Path:
        return self.root / "animated.mp4"

    def clip_path(self, index: int) -> Path:
        return self.root / f"clip{index:02d}.mp4"

    def take_path(self, index: int, key: str, seed: int) -> Path:
        return self.root / f"take{index:02d}-{key}-{seed}.mp4"

    def append_take_event(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def take_events(self) -> list[dict[str, Any]]:
        return self.events

    def animation_prompts(self) -> dict[int, str]:
        return {}

    def animation_checks(self) -> dict[int, list[str]]:
        return {}

    def animation_gates(self) -> dict[int, dict[str, float]]:
        return {}

    def thumbnail_path(self) -> Path:
        return self.root / "thumb.png"


class FakeImages:
    def __init__(self, calls: Calls) -> None:
        self.calls = calls

    def generate(self, prompt: str, seed: int, out: Path) -> None:
        self.calls.append(f"image {out.name} seed={seed}")
        out.write_text(prompt)


class FakeVoice:
    def __init__(self, calls: Calls) -> None:
        self.calls = calls

    def synthesize(self, text: str, out: Path, seed: int = 7) -> None:
        self.calls.append("voice")
        out.write_text(text)


class FakeTranscriber:
    def __init__(self, calls: Calls, words: list[Word]) -> None:
        self.calls, self.words = calls, words

    def transcribe(self, audio: Path) -> list[Word]:
        self.calls.append("transcribe")
        return self.words


def fake_duration(media: Path) -> float:
    return 6.0


def fake_renderer(calls: Calls) -> Callable[[Timeline, Path, Path], None]:
    return lambda timeline, workdir, out: calls.append(f"render {len(timeline.shots)} shots")


def fake_thumbnail(calls: Calls) -> Callable[[Path, list[str], Path], None]:
    return lambda image, lines, out: calls.append(f"thumbnail {' / '.join(lines)}")


def fake_dossier(topic: str = "") -> dict[str, Any]:
    """A sourced era dossier: one documented event, one legend, a character with a look."""
    src = {"sources": ["https://en.wikipedia.org/wiki/Rex"]}
    return {
        "events": [
            {
                "id": "e1",
                "date": "1900",
                "place": "Riverside",
                "people": ["Rex"],
                "fact": "Rex crossed the river",
                "certainty": "documented",
            }
            | src,
            {
                "id": "e2",
                "date": "1901",
                "place": "Riverside",
                "people": ["Rex"],
                "fact": "Rex was made captain",
                "certainty": "legend",
            }
            | src,
        ],  # fmt: skip
        "characters": [{"name": "Rex", "kind": "animal", "role": "hero", "look": "short-haired terrier"} | src],
        "places": [{"name": "Riverside", "show": ["river bank"], "never": ["cars"]} | src],
        "dress": [{"who": "ferry crew", "show": ["wool coat"], "never": ["hi-vis"]} | src],
        "mood": [{"where": "Riverside", "show": ["mist"]} | src],
        "myths": [{"claim": "Rex was made captain", "verdict": "legend", "say": "the story goes"} | src],
        "read": src["sources"],
    }


GOOD_LINES = ["How did a small terrier cross a wide and angry river all alone?"] + [
    f"Line {n}: the little dog paddled on through cold grey water, past the ferry and its crew." for n in range(2, 8)
]


class FakeWriter:
    """The research agent's model: picks the first allowed tool and writes from queued scripts."""

    def __init__(self, scripts: list[list[tuple[str, list[str]]]]) -> None:
        self.scripts = scripts  # one per write_script call: [(line, event ids), ...]
        self.instructions: list[str] = []

    def step(self, state: Any, tools: dict[str, str]) -> dict[str, Any]:
        return {"tool": next(iter(tools)), "instruction": "; ".join(state.lint or []), "why": "test"}

    def script(self, dossier: dict[str, Any], brief: str, instruction: str) -> dict[str, Any]:
        lines, _ = self.scripts.pop(0), self.instructions.append(instruction)
        return {"hook": ["THE DOG"], "lines": [{"text": t, "events": e, "prompt": f"p {t}"} for t, e in lines]}

    def subject(self, dossier: dict[str, Any]) -> dict[str, Any]:
        return {"subject": "a small terrier", "must": ["short hair"], "never": ["long tail"], "avoid_in_motion": []}

    def package(self, dossier: dict[str, Any], narration: list[str], instruction: str) -> dict[str, Any]:
        return {"title": "The Dog Nobody Could Stop", "options": ["A Dog Against a River"], "description": "Rex swam."}
