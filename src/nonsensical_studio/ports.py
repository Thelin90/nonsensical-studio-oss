"""The ports: what the application needs from the outside world (models, files, the lake, research sources).
Adapters implement them; tests pass fakes. One file, grouped by area."""

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from nonsensical_studio.models.animation.clip_score import ClipScore
from nonsensical_studio.models.animation.verdict import Verdict
from nonsensical_studio.models.render.timeline import Timeline
from nonsensical_studio.models.research.benchmark import BenchmarkChannel, BenchmarkVideo
from nonsensical_studio.models.research.demand import Demand
from nonsensical_studio.models.research.topic import ScoredTopic, Topic
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word

# --- animation ---


class ClipJudge(Protocol):
    version: str  # bump when the judge prompt changes, so cached verdicts are judged again

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict: ...


class ClipScorer(Protocol):
    def score(self, clip: Path, source: Path) -> ClipScore: ...


PeopleDetector = Callable[[Path, Path], dict[str, Any]]  # (take, still) -> people_worker.py's boxes


class VideoAnimator(Protocol):
    def animate(self, image: Path, prompt: str, seed: int, out: Path, frames: int) -> None: ...


# --- audio ---


class MusicGenerator(Protocol):  # instrumental background music from a style description
    def generate(self, style: str, seconds: float, seed: int, out: Path) -> None: ...


class Transcriber(Protocol):
    def transcribe(self, audio: Path) -> list[Word]: ...


class VoiceSynthesizer(Protocol):
    def synthesize(self, text: str, out: Path, seed: int = 7) -> None: ...


# --- lake ---


Row = dict[str, Any]


class Lake(Protocol):
    """Where the data lake lives (docs/data-lake.md): Delta tables, the Lance search table, raw and processed files.

    Local folder for tests and offline work, a private Cloudflare R2 bucket in use; the code path is the same.
    """

    def read(self, table: str) -> list[Row]: ...
    def write(self, table: str, rows: list[Row]) -> None: ...  # replace the table (a new Delta version)
    def append(self, table: str, rows: list[Row]) -> None: ...
    def put_file(self, local: Path, key: str) -> None: ...  # upload once; key like raw/<project>/...
    def delete_file(self, key: str) -> None: ...
    def local_path(self, key: str, checksum: str) -> Path: ...  # load once to disk, then always read locally
    def index_search(self, rows: list[Row]) -> None: ...  # Lance feat_search, BM25 over `text`
    def search(self, query: str, limit: int = 5) -> list[Row]: ...
    def search_rows(self) -> list[Row]: ...
    def set_stored_bytes(self, n: int) -> None: ...  # bucket size from bronze, for the free-tier guard


class LakeQuery(Protocol):
    """SQL over the lake (docs/data-lake.md, "The Explorer"): Delta and Lance read natively, plus search."""

    def catalog(self) -> list[dict[str, Any]]: ...  # [{schema, table, format, columns: [{name, type}]}]
    def query(self, sql: str) -> dict[str, Any]: ...  # {columns, rows, truncated, ms} or raises ValueError
    def history(self, schema: str, table: str) -> list[dict[str, Any]]: ...  # Delta commits, newest first
    def media_path(self, key: str) -> Path: ...  # a local file for a raw/ or processed/ key (fetched once)


class MediaCodec(Protocol):
    """Checksums and the storage transcodes (docs/data-lake.md, "Storage")."""

    def sha256(self, path: Path) -> str: ...
    def to_webp(self, src: Path, dest: Path, lossless: bool) -> Path: ...
    def video_archive(self, src: Path, dest: Path) -> Path: ...
    def frame_count(self, path: Path) -> int: ...
    def contact_sheet(self, clip: Path, still: Path, folder: Path) -> tuple[Path, Path]: ...


# --- machine ---


Step = Callable[[str], str]  # topic -> what happened, in one line; raises domain.machine.states.Failed to fail it
ContinuityJudge = Callable[[Row], list[Row]]  # an outbox event -> findings ({topic, shot, kind, reason})


class Outbox(Protocol):
    """machine.db's events, consumers' high-water marks and open findings (adapters/machine/store.py)."""

    def events(self, consumer: str, topic: str | None = None) -> list[Row]: ...
    def mark(self, consumer: str, topic: str | None = None) -> int: ...
    def consume(self, consumer: str, event: int, findings: list[Row]) -> None: ...


class MachineStore(Protocol):
    """Each topic's state and a log of every step run (adapters/machine/store.py)."""

    def topics(self) -> list[Row]: ...
    def steps(self) -> list[Row]: ...
    def started_today(self) -> dict[str, int]: ...  # step -> runs started today
    def start(self, topic: str, step: str) -> int: ...
    def finish(self, run: int, topic: str, old: str, new: str, result: str = "", error: str = "") -> bool: ...


class ScriptWriter(Protocol):
    """The research agent's open model (adapters/llm/script_writer.py): its next tool, and what each tool writes."""

    def step(self, state: Any, tools: dict[str, str]) -> Row: ...
    def script(self, dossier: Row, brief: str, instruction: str) -> Row: ...  # {"hook", "lines": [{text, events,...}]}
    def subject(self, dossier: Row) -> Row: ...  # {"subject", "must", "never", "avoid_in_motion"}
    def package(self, dossier: Row, narration: list[str], instruction: str) -> Row: ...  # {"title", "options", ...}


# --- project ---


class ProjectRepository(Protocol):
    """Where one short's inputs and outputs live."""

    root: Path

    def load_script(self) -> Script: ...
    def caption_fixes(self) -> dict[str, str]: ...
    def shot_path(self, index: int) -> Path: ...
    def try_path(self, index: int, seed: int) -> Path: ...
    def edit_path(self, index: int, kind: str) -> Path: ...
    def voice_path(self) -> Path: ...
    def music_path(self) -> Path: ...
    def save_words(self, words: list[Word]) -> None: ...
    def load_words(self) -> list[Word]: ...
    def save_timeline(self, timeline: Timeline) -> None: ...
    def work_dir(self) -> Path: ...
    def video_path(self) -> Path: ...
    def animated_video_path(self) -> Path: ...
    def clip_path(self, index: int) -> Path: ...
    def take_path(self, index: int, key: str, seed: int) -> Path: ...
    def append_take_event(self, event: dict[str, Any]) -> None: ...
    def take_events(self) -> list[dict[str, Any]]: ...
    def animation_prompts(self) -> dict[int, str]: ...
    def animation_checks(self) -> dict[int, list[str]]: ...
    def animation_gates(self) -> dict[int, dict[str, float]]: ...
    def thumbnail_path(self) -> Path: ...


# --- render ---


MediaProbe = Callable[[Path], float]  # seconds of a media file
ThumbnailRenderer = Callable[[Path, list[str], Path], None]  # (picture, title lines, out)
VideoRenderer = Callable[[Timeline, Path, Path], None]  # (timeline, workdir, out)


# --- research ---

ArchiveSearch = Callable[[str, int], list[dict[str, str]]]  # (query, limit) -> {url, archive, title, licence, credit}
Download = Callable[[str], bytes]  # url -> the file


class BenchmarkSource(Protocol):  # a channel's Shorts: its most popular ones, or its latest ones
    def shorts(self, handle: str, popular: bool) -> list[BenchmarkVideo]: ...


class BenchmarkStore(Protocol):
    def channels(self) -> list[BenchmarkChannel]: ...
    def save(self, handle: str, videos: list[BenchmarkVideo]) -> None: ...
    def load(self, handle: str) -> list[BenchmarkVideo]: ...


class InterestSource(Protocol):
    """General public interest in a topic (e.g. Wikipedia page views)."""

    # (average daily views over the last 30 days, last 30 days vs the 90 before)
    def interest(self, wikipedia_title: str) -> tuple[float, float]: ...


class TopicBacklog(Protocol):
    """Ranked list of topics to make next, and the ones already made."""

    def save(self, ranked: list[ScoredTopic]) -> None: ...
    def used(self) -> set[str]: ...
    def mark_used(self, name: str) -> None: ...


class TopicIdeas(Protocol):
    """Proposes candidate topics (with angle, hook, title and fact checks), avoiding ones already made."""

    def propose(self, niche: str, count: int, avoid: list[str]) -> list[Topic]: ...


class TrendSource(Protocol):
    """Search-interest momentum (e.g. Google Trends)."""

    # last 4 weeks of search interest vs the 8 weeks before (1.0 = flat, 2.0 = doubled)
    def momentum(self, query: str) -> float: ...


YoutubeDemand = Callable[[str], Demand]  # topic -> YouTube demand


# --- stills ---


class ImageEditor(Protocol):
    def edit(self, image: Path, instruction: str, seed: int, out: Path, references: tuple[Path, ...] = ()) -> None: ...


class ImageGenerator(Protocol):
    def generate(self, prompt: str, seed: int, out: Path) -> None: ...
