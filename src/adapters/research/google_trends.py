"""Search momentum for a topic from Google Trends."""

import json
import sys
import time
from datetime import date
from pathlib import Path

PAUSE = 5.0  # Google Trends rate-limits hard; space requests out
NEUTRAL = 1.0  # reported when Google refuses, so research continues


class GoogleTrends:
    """Google search momentum via pytrends (unofficial, can break or be rate-limited).

    Results are cached per query per day in research/trends-cache.json.
    """

    def __init__(self, cache_dir: Path) -> None:
        self.cache_path = cache_dir / "trends-cache.json"
        self.cache: dict[str, float] = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self._last_call = 0.0

    def momentum(self, query: str) -> float:
        key = f"{date.today()}|{query}"
        if key in self.cache:
            return self.cache[key]
        try:
            from pytrends.request import TrendReq  # optional dependency, imported only when used

            wait = PAUSE - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            trends = TrendReq(hl="en-GB", tz=0, timeout=(10, 25), retries=2, backoff_factor=1.5)
            trends.build_payload([query], timeframe="today 3-m")
            series = trends.interest_over_time()
            values = [float(v) for v in series[query].tolist()] if not series.empty else []
        except Exception as e:  # rate limits, layout changes, network: never stop the research
            print(f"  google trends: no data for {query!r} ({type(e).__name__}); counting as flat", file=sys.stderr)
            return NEUTRAL
        result = _momentum(values)
        self.cache[key] = result
        self.cache_path.write_text(json.dumps(self.cache, indent=0))
        return result


def _momentum(values: list[float]) -> float:
    """Weekly-ish series: mean of the last 4 points vs the 8 before."""
    if len(values) < 12:
        return NEUTRAL
    recent, before = values[-4:], values[-12:-4]
    base = sum(before) / len(before)
    return round((sum(recent) / len(recent)) / base, 3) if base > 0 else NEUTRAL
