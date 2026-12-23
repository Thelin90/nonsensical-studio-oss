"""Propose topics, measure interest in them and rank them."""

from dataclasses import replace

from nonsensical_studio.domain.research.scoring import Weights, rank
from nonsensical_studio.models.research.demand import Demand
from nonsensical_studio.models.research.topic import ScoredTopic, Topic
from nonsensical_studio.ports.research.interest_source import InterestSource
from nonsensical_studio.ports.research.topic_backlog import TopicBacklog
from nonsensical_studio.ports.research.topic_ideas import TopicIdeas
from nonsensical_studio.ports.research.trend_source import TrendSource
from nonsensical_studio.ports.research.youtube_demand import YoutubeDemand


def research_topics(
    ideas: TopicIdeas,
    interest: InterestSource,
    backlog: TopicBacklog,
    niche: str = "absurd and surprising history",
    count: int = 15,
    weights: Weights | None = None,
    trends: TrendSource | None = None,
    youtube: YoutubeDemand | None = None,
) -> list[ScoredTopic]:
    """Propose topics, measure each one's popularity, rank them, and save the backlog."""
    used = backlog.used()
    enriched: list[Topic] = []
    for topic in ideas.propose(niche, count, sorted(used)):
        daily, trend = interest.interest(topic.wikipedia_title)
        d = youtube(topic.name) if youtube else Demand()
        signals = replace(
            topic.signals,
            wiki_daily_views=daily,
            wiki_trend=trend,
            google_momentum=trends.momentum(topic.name) if trends else topic.signals.google_momentum,
            youtube_top_views=d.top_views,
            breakout_score=d.breakout_score,
            saturated_videos=d.saturated_videos,
        )
        enriched.append(replace(topic, signals=signals))
    ranked = rank(enriched, used, weights or Weights())
    backlog.save(ranked)
    return ranked
