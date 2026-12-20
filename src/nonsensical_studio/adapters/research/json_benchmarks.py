"""Benchmark channels and their Shorts, stored as JSON in research/."""

import json
from dataclasses import asdict
from pathlib import Path

from nonsensical_studio.models.research.benchmark import BenchmarkChannel, BenchmarkVideo


class JsonBenchmarks:
    """research/benchmarks.json lists the channels; research/benchmarks/<handle>.json holds their Shorts."""

    def __init__(self, research: Path) -> None:
        self.index = research / "benchmarks.json"
        self.dir = research / "benchmarks"

    def channels(self) -> list[BenchmarkChannel]:
        if not self.index.exists():
            return []
        return [BenchmarkChannel(c["handle"], c.get("why", "")) for c in json.loads(self.index.read_text())]

    def _path(self, handle: str) -> Path:
        return self.dir / f"{handle.lstrip('@')}.json"

    def save(self, handle: str, videos: list[BenchmarkVideo]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._path(handle).write_text(json.dumps([asdict(v) for v in videos], indent=1))

    def load(self, handle: str) -> list[BenchmarkVideo]:
        path = self._path(handle)
        return [BenchmarkVideo(**v) for v in json.loads(path.read_text())] if path.exists() else []
