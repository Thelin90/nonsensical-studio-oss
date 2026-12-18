from application.research_topics import research_topics
from models.demand import Demand
from models.topic import ScoredTopic, Topic


class Ideas:
    def __init__(self) -> None:
        self.avoided: list[str] = []

    def propose(self, niche: str, count: int, avoid: list[str]) -> list[Topic]:
        self.avoided = avoid
        return [
            Topic("Emu War", "Emu_War", "", "Australia lost a war to birds.", "Lost a War to Birds"),
            Topic("Pig War", "Pig_War", "", "A war over a pig.", "War Over a Pig"),
            Topic("Quiet Year", "Nothing", "", "Nothing happened.", "Nothing"),
        ]


class Interest:
    def interest(self, wikipedia_title: str) -> tuple[float, float]:
        return {"Emu_War": (4000.0, 1.2), "Pig_War": (1500.0, 1.0)}.get(wikipedia_title, (5.0, 1.0))


class Youtube:
    def demand(self, topic: str) -> Demand:
        return {"Emu War": Demand([10_000_000, 6_000_000], 200.0, 2)}.get(topic, Demand([3_000], 0.0, 0))


class Backlog:
    def __init__(self) -> None:
        self.saved: list[ScoredTopic] = []

    def save(self, ranked: list[ScoredTopic]) -> None:
        self.saved = ranked

    def used(self) -> set[str]:
        return {"Pig War"}

    def mark_used(self, name: str) -> None:
        pass


class Trends:
    def momentum(self, query: str) -> float:
        return 2.0 if query == "Emu War" else 1.0


def test_google_momentum_is_recorded() -> None:
    ranked = research_topics(Ideas(), Interest(), Youtube(), Backlog(), trends=Trends())
    emu = next(s for s in ranked if s.topic.name == "Emu War")
    assert emu.topic.signals.google_momentum == 2.0


def test_research_ranks_proven_topics_first_and_skips_used() -> None:
    ideas, backlog = Ideas(), Backlog()
    ranked = research_topics(ideas, Interest(), Youtube(), backlog)
    assert ideas.avoided == ["Pig War"]
    assert ranked[0].topic.name == "Emu War"
    assert ranked[0].topic.signals.wiki_daily_views == 4000.0
    assert ranked[-1].topic.name == "Pig War"  # already made goes last
    assert backlog.saved == ranked


def test_benchmark_summary_finds_title_style_and_medians() -> None:
    from domain.benchmarks import summarise
    from models.benchmark import BenchmarkVideo

    vids = [
        BenchmarkVideo("This Bear was an actual SOLDIER", 18_000_000, 178, "2025-04-15"),
        BenchmarkVideo("Wombats are TANKS", 18_000_000, 105, "2025-03-02"),
        BenchmarkVideo("Just a lil guy", 6_000_000, 149, "2026-04-23"),
    ]
    s = summarise("@moreparz", vids, top=2)
    assert s.median_views == 18_000_000 and s.median_seconds == 149
    assert s.caps_word_share == 0.67
    assert s.top_titles[0].startswith("This Bear was an actual SOLDIER")
