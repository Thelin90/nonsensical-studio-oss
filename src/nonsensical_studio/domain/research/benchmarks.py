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


def spikes(heatmap: list[dict[str, float]], top: int = 3, min_gap: float = 3.0) -> list[tuple[float, float]]:
    """The most re-watched moments of a video, from yt-dlp's `heatmap` (YouTube's "most replayed").

    Each heatmap bucket has start_time, end_time and value (0..1). Returns up to `top` (start, end)
    windows, highest replay first, at least `min_gap` seconds apart so one moment is not counted twice.
    """
    picked: list[tuple[float, float]] = []
    for b in sorted(heatmap, key=lambda b: b["value"], reverse=True):
        start, end = float(b["start_time"]), float(b["end_time"])
        if all(abs(start - s) >= min_gap for s, _ in picked):
            picked.append((start, end))
        if len(picked) == top:
            break
    return picked


def caption_at(captions: list[tuple[float, float, str]], window: tuple[float, float]) -> str:
    """The caption text spoken during a (start, end) window: the subtopic viewers re-watched."""
    start, end = window
    return " ".join(t for s, e, t in captions if e > start and s < end).strip()
