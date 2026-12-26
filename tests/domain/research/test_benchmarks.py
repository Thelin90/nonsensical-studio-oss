from nonsensical_studio.domain.research.benchmarks import summarise
from nonsensical_studio.models.research.benchmark import BenchmarkVideo


def test_benchmark_summary_finds_title_style_and_medians() -> None:
    vids = [
        BenchmarkVideo("This Bear was an actual SOLDIER", 18_000_000, 178, "2025-04-15"),
        BenchmarkVideo("Wombats are TANKS", 18_000_000, 105, "2025-03-02"),
        BenchmarkVideo("Just a lil guy", 6_000_000, 149, "2026-04-23"),
    ]
    s = summarise("@moreparz", vids, top=2)
    assert s.median_views == 18_000_000 and s.median_seconds == 149
    assert s.caps_word_share == 0.67
    assert s.top_titles[0].startswith("This Bear was an actual SOLDIER")
