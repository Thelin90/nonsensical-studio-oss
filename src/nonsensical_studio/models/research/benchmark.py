from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkVideo:
    """One Short from a channel we learn from."""

    title: str
    views: int
    seconds: int
    published: str  # ISO date


@dataclass(frozen=True)
class BenchmarkChannel:
    handle: str
    why: str


@dataclass(frozen=True)
class BenchmarkSummary:
    handle: str
    videos: int
    median_views: int
    median_seconds: int
    caps_word_share: float  # share of titles with a whole word in CAPITALS ("This Goat was an actual POSTMAN")
    top_titles: list[str]
