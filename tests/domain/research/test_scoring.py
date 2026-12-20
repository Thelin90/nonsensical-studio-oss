from nonsensical_studio.domain.research.scoring import normalise, rank, rejection, score_topic
from nonsensical_studio.models.research.topic import Topic, TopicSignals


def topic(name: str = "Emu War", **kw: object) -> Topic:
    signals = kw.pop("signals", TopicSignals())
    base: dict[str, object] = {
        "name": name,
        "wikipedia_title": name.replace(" ", "_"),
        "angle": "",
        "hook_line": "Australia lost a war to birds.",
        "title": name,
    }
    base.update(kw)
    return Topic(signals=signals, **base)  # type: ignore[arg-type]


def test_proven_demand_beats_unknown_topic() -> None:
    hot = topic("Hot", signals=TopicSignals(youtube_top_views=[10_000_000, 6_000_000], wiki_daily_views=5_000))
    cold = topic("Cold", signals=TopicSignals(youtube_top_views=[2_000], wiki_daily_views=3))
    assert score_topic(hot).score > score_topic(cold).score


def test_saturation_lowers_score() -> None:
    s = TopicSignals(youtube_top_views=[5_000_000])
    fresh = topic(signals=s)
    crowded = topic(signals=TopicSignals(youtube_top_views=[5_000_000], saturated_videos=10))
    assert score_topic(crowded).score < score_topic(fresh).score


def test_anniversary_within_two_weeks_counts() -> None:
    assert normalise(TopicSignals(days_to_anniversary=5))["anniversary"] == 1.0
    assert normalise(TopicSignals(days_to_anniversary=40))["anniversary"] == 0.0


def test_myths_rejected_unless_myth_busting() -> None:
    assert rejection(topic(is_myth=True)) is not None
    assert rejection(topic(is_myth=True, myth_busting=True)) is None


def test_off_brand_topic_rejected() -> None:
    assert "does not fit" in (rejection(topic(channel_fit=False, fit_reason="modern politics")) or "")


def test_long_hook_rejected() -> None:
    assert rejection(topic(hook_line="In the year 1932 the government of Western Australia decided")) is not None


def test_rank_puts_used_and_rejected_last() -> None:
    big = TopicSignals(youtube_top_views=[50_000_000])
    ranked = rank(
        [topic("Used", signals=big), topic("Myth", signals=big, is_myth=True), topic("New")],
        used={"Used"},
    )
    assert ranked[0].topic.name == "New"
