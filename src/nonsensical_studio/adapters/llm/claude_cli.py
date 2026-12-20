"""Research through headless Claude Code (`claude -p`), which can use the vidIQ connector."""

import json
import re
import subprocess
from typing import Any

from nonsensical_studio.config import CHANNEL_PROFILE, CLAUDE_MODEL
from nonsensical_studio.models.research.benchmark import BenchmarkVideo
from nonsensical_studio.models.research.demand import Demand
from nonsensical_studio.models.research.topic import Topic

VIDIQ_TOOLS = ",".join(
    f"mcp__claude_ai_vidIQ_for_Claude__{t}"
    for t in ("vidiq_youtube_search", "vidiq_outliers", "vidiq_keyword_research", "vidiq_channel_videos")
)


def ask_claude_json(prompt: str, allowed_tools: str = "", timeout: int = 600, kind: str = "") -> Any:
    """Run one headless Claude request and parse the JSON value in its answer (traced: adapters/llm/trace.py)."""
    from nonsensical_studio.adapters.llm.trace import traced

    return traced(kind, f"claude:{CLAUDE_MODEL}", prompt, [], lambda: _ask(prompt, allowed_tools, timeout))


def _ask(prompt: str, allowed_tools: str, timeout: int) -> Any:
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--model", CLAUDE_MODEL]
    if allowed_tools:
        cmd += ["--allowedTools", allowed_tools]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=True).stdout
    text = json.loads(out).get("result", "")
    match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON in Claude's answer: {text[:300]}")
    return json.loads(match.group(1))


class ClaudeTopicIdeas:
    """Topic ideas, shaped by our playbook and by titles proven on the benchmark channels."""

    def __init__(self, playbook: str = "", proven: str = "") -> None:
        self.playbook, self.proven = playbook, proven

    def propose(self, niche: str, count: int, avoid: list[str]) -> list[Topic]:
        prompt = f"""You research topics for this YouTube channel:
{CHANNEL_PROFILE}
What we have learned works (playbook):
{self.playbook or "-"}
Shorts that reached millions on channels we learn from (topic, title style; do not copy, find our own stories
in the same appeal - especially absurd ANIMAL history):
{self.proven or "-"}
Niche focus for this batch: {niche}.
Propose {count} true, well-documented stories that fit the channel exactly, with an absurd twist a viewer
grasps in 3 seconds. Prefer stories proven to go viral elsewhere, told from a fresher angle.
Do not propose: {avoid}.
Judge each honestly: channel_fit=false (with fit_reason) if it breaks any "does not fit" rule;
is_myth=true for popular stories historians reject.
Answer with only a JSON array; each item:
{{"name": str, "wikipedia_title": str (exact English Wikipedia article title), "angle": str,
"hook_line": str (max 9 words), "title": str (max 50 chars, curiosity gap, no clickbait lies),
"fact_checkable": bool, "is_myth": bool, "myth_busting": bool, "ad_friendly": bool,
"channel_fit": bool, "fit_reason": str}}"""
        items = ask_claude_json(prompt, kind="topic_ideas")
        return [Topic(**{k: v for k, v in item.items() if k in Topic.__dataclass_fields__}) for item in items]


class ClaudeVidiqDemand:
    """YouTube demand via vidIQ (about 10 credits per topic)."""

    def demand(self, topic: str) -> Demand:
        prompt = f"""Use vidIQ to measure YouTube Shorts demand for the history topic "{topic}":
1. vidiq_youtube_search (type video, videoDuration short, order viewCount, limit 10) for the topic.
2. vidiq_outliers (contentType short, keyword the topic, maxSubscribers 100000, limit 10).
Answer with only JSON: {{"top_views": [view counts of the 5 most viewed results],
"breakout_score": highest outlier/breakout score found (0 if none),
"saturated_videos": number of results over 1,000,000 views published in the last 6 months}}"""
        try:
            d = ask_claude_json(prompt, VIDIQ_TOOLS, kind="demand")
        except ValueError as e:
            # no JSON back (for example out of vidIQ credits): unknown demand, not a crash
            print(f"  vidiq: no numbers for {topic!r} ({str(e)[:120]}); counting as unknown")
            return Demand([], 0.0, 0)
        # vidIQ can answer with nulls (no results, or the tool was not reachable): count those as unknown, not a crash
        return Demand(
            [int(v) for v in d.get("top_views") or [] if v is not None],
            float(d.get("breakout_score") or 0),
            int(d.get("saturated_videos") or 0),
        )


class ClaudeVidiqBenchmarks:
    """A channel's Shorts via vidIQ vidiq_channel_videos (5 credits per call)."""

    def shorts(self, handle: str, popular: bool) -> list[BenchmarkVideo]:
        flag = str(popular).lower()
        prompt = f"""Call vidiq_channel_videos with channelId "{handle}", videoFormat "short", popular {flag}.
Answer with only a JSON array of every video returned:
[{{"title": str, "views": int, "seconds": int (duration in seconds), "published": "YYYY-MM-DD"}}]"""
        items = ask_claude_json(prompt, VIDIQ_TOOLS, kind="benchmarks")
        return [BenchmarkVideo(i["title"], int(i["views"]), int(i["seconds"]), i["published"]) for i in items]
