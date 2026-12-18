from dataclasses import dataclass, field


@dataclass(frozen=True)
class TopicSignals:
    """Popularity evidence for one candidate topic, gathered by research adapters."""

    youtube_top_views: list[int] = field(default_factory=list)  # views of the biggest existing videos
    breakout_score: float = 0.0  # best small-channel outlier score (views / channel's typical views)
    wiki_daily_views: float = 0.0  # Wikipedia page views per day, last 30 days
    wiki_trend: float = 1.0  # last 30 days vs the 90 before (1.0 = flat)
    google_momentum: float = 1.0  # Google Trends recent vs earlier interest (1.0 = flat)
    niche_growth: float = 0.0  # growth of the topic's niche on YouTube (0.5 = +50%)
    days_to_anniversary: int | None = None
    saturated_videos: int = 0  # videos over 1M views in the last 6 months


@dataclass(frozen=True)
class Topic:
    """A candidate short, with its angle and the checks that gate it."""

    name: str
    wikipedia_title: str
    angle: str  # the fresh take that makes ours different
    hook_line: str  # the opening line, said in under 3 seconds
    title: str
    fact_checkable: bool = True  # well-documented sources exist
    is_myth: bool = False  # popular story that historians reject
    myth_busting: bool = False  # we tell it as "this famous story is fake"
    ad_friendly: bool = True  # no gore or imagery advertisers avoid
    channel_fit: bool = True  # matches the channel profile (absurd, true, paintable, dry humour)
    fit_reason: str = ""
    signals: TopicSignals = field(default_factory=TopicSignals)


@dataclass(frozen=True)
class ScoredTopic:
    topic: Topic
    score: float
    reasons: list[str]
    rejected: str | None = None  # why it fails a hard filter
