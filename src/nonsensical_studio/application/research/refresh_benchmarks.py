"""Pull the benchmark channels' Shorts and summarise what works."""

from nonsensical_studio.domain.research.benchmarks import summarise, unique_by_title
from nonsensical_studio.models.research.benchmark import BenchmarkSummary
from nonsensical_studio.ports.research.benchmark_source import BenchmarkSource
from nonsensical_studio.ports.research.benchmark_store import BenchmarkStore


def refresh_benchmarks(source: BenchmarkSource, store: BenchmarkStore) -> list[BenchmarkSummary]:
    """Pull each benchmark channel's popular and latest Shorts, save them, and summarise what works."""
    summaries = []
    for channel in store.channels():
        videos = unique_by_title(source.shorts(channel.handle, True) + source.shorts(channel.handle, False))
        store.save(channel.handle, videos)
        summaries.append(summarise(channel.handle, videos))
    return summaries


def benchmark_digest(store: BenchmarkStore, per_channel: int = 8) -> str:
    """Short text of proven titles, for prompts that propose new topics."""
    lines = []
    for channel in store.channels():
        s = summarise(channel.handle, store.load(channel.handle), per_channel)
        if s.videos:
            lines.append(
                f"{channel.handle} (median {s.median_views / 1e6:.1f}M views, {s.median_seconds}s): "
                + "; ".join(s.top_titles)
            )
    return "\n".join(lines)
