from dataclasses import dataclass, field


@dataclass(frozen=True)
class Demand:
    """How a topic already performs on YouTube Shorts."""

    top_views: list[int] = field(default_factory=list)  # biggest existing Shorts on the topic
    breakout_score: float = 0.0  # best small-channel outlier on the topic
    saturated_videos: int = 0  # videos over 1M views in the last 6 months
