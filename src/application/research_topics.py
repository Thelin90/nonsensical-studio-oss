from dataclasses import replace

from domain.scoring import Weights, rank
from models.topic import ScoredTopic, Topic
from ports.interest_source import InterestSource
from ports.topic_backlog import TopicBacklog
from ports.topic_ideas import TopicIdeas
from ports.trend_source import TrendSource
from ports.youtube_demand import YoutubeDemand


def research_topics(
    ideas: TopicIdeas,
    interest: InterestSource,
    youtube: YoutubeDemand,
    backlog: TopicBacklog,
    niche: str = "absurd and surprising history",
    count: int = 15,
    weights: Weights | None = None,
    trends: TrendSource | None = None,
) -> list[ScoredTopic]:
    """Propose topics, measure each one's popularity, rank them, and save the backlog."""
    used = backlog.used()
    enriched: list[Topic] = []
    for topic in ideas.propose(niche, count, sorted(used)):
        daily, trend = interest.interest(topic.wikipedia_title)
        d = youtube.demand(topic.name)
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
