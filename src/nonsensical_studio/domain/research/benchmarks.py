"""What a benchmark channel's Shorts have in common, and their most replayed moments."""

import re
from statistics import median

from nonsensical_studio.models.research.benchmark import BenchmarkSummary, BenchmarkVideo

CAPS_WORD = re.compile(r"\b[A-Z]{3,}\b")


def summarise(handle: str, videos: list[BenchmarkVideo], top: int = 10) -> BenchmarkSummary:
    """What a benchmark channel's Shorts have in common: typical views, length, title style, best titles."""
    if not videos:
        return BenchmarkSummary(handle, 0, 0, 0, 0.0, [])
    best = sorted(videos, key=lambda v: v.views, reverse=True)
    caps = sum(1 for v in videos if CAPS_WORD.search(v.title)) / len(videos)
    return BenchmarkSummary(
        handle,
        len(videos),
        int(median(v.views for v in videos)),
        int(median(v.seconds for v in videos)),
        round(caps, 2),
        [f"{v.title} ({v.views / 1e6:.1f}M)" for v in best[:top]],
    )


def unique_by_title(videos: list[BenchmarkVideo]) -> list[BenchmarkVideo]:
    seen: dict[str, BenchmarkVideo] = {}
    for v in videos:
        if v.title not in seen or v.views > seen[v.title].views:
            seen[v.title] = v
    return list(seen.values())
