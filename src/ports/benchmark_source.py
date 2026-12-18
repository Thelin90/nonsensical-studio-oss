from typing import Protocol

from models.benchmark import BenchmarkVideo


class BenchmarkSource(Protocol):
    """A channel's Shorts: its most popular ones, or its latest ones."""

    def shorts(self, handle: str, popular: bool) -> list[BenchmarkVideo]: ...
