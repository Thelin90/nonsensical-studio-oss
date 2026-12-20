"""Rank candidate topics by how likely they are to go viral. Pure: no I/O."""

import math
from dataclasses import dataclass

from nonsensical_studio.models.research.topic import ScoredTopic, Topic, TopicSignals

MAX_HOOK_WORDS = 9  # about 3 seconds of narration


@dataclass(frozen=True)
class Weights:
    """Re-fitted monthly against our own results (research/weights.json)."""

    youtube_demand: float = 0.30
    breakout: float = 0.20
    wikipedia: float = 0.15
    google_momentum: float = 0.10
    niche_growth: float = 0.10
    anniversary: float = 0.10
    saturation_penalty: float = 0.15


DEFAULT_WEIGHTS = Weights()


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def normalise(s: TopicSignals) -> dict[str, float]:
    """Each signal mapped to 0..1."""
    top = sorted(s.youtube_top_views, reverse=True)[:5]
    demand = sum(math.log10(v + 1) for v in top) / len(top) if top else 0.0
    return {
        "youtube_demand": _clamp((demand - 4) / 4),  # 10k views -> 0, 100M -> 1
        "breakout": _clamp(math.log10(s.breakout_score + 1) / 3),  # 1000x outlier -> 1
        "wikipedia": _clamp(math.log10(s.wiki_daily_views + 1) / 4) * _clamp(s.wiki_trend / 2 + 0.5),
        "google_momentum": _clamp(s.google_momentum / 2),
        "niche_growth": _clamp(s.niche_growth),
        "anniversary": 1.0 if s.days_to_anniversary is not None and 0 <= s.days_to_anniversary <= 14 else 0.0,
        "saturation": _clamp(s.saturated_videos / 10),
    }


def rejection(topic: Topic) -> str | None:
    if not topic.channel_fit:
        return f"does not fit the channel ({topic.fit_reason or 'off-brand'})"
    if not topic.fact_checkable:
        return "no solid sources"
    if topic.is_myth and not topic.myth_busting:
        return "popular myth (only usable as myth-busting)"
    if not topic.ad_friendly:
        return "not advertiser friendly"
    if len(topic.hook_line.split()) > MAX_HOOK_WORDS:
        return f"hook longer than {MAX_HOOK_WORDS} words"
    return None


def score_topic(topic: Topic, w: Weights = DEFAULT_WEIGHTS) -> ScoredTopic:
    n = normalise(topic.signals)
    parts = {
        "youtube demand": w.youtube_demand * n["youtube_demand"],
        "small-channel breakout": w.breakout * n["breakout"],
        "wikipedia interest": w.wikipedia * n["wikipedia"],
        "google momentum": w.google_momentum * n["google_momentum"],
        "niche growth": w.niche_growth * n["niche_growth"],
        "anniversary soon": w.anniversary * n["anniversary"],
        "saturation": -w.saturation_penalty * n["saturation"],
    }
    reasons = [f"{k} {v:+.2f}" for k, v in sorted(parts.items(), key=lambda kv: -abs(kv[1])) if abs(v) >= 0.01]
    return ScoredTopic(topic, round(sum(parts.values()), 3), reasons, rejection(topic))


def rank(topics: list[Topic], used: set[str], w: Weights = DEFAULT_WEIGHTS) -> list[ScoredTopic]:
    """Best first; rejected and already-made topics last."""
    scored = [score_topic(t, w) for t in topics]
    return sorted(scored, key=lambda s: (s.rejected is not None or s.topic.name in used, -s.score))
