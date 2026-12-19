"""Public interest in a topic from Wikipedia page views."""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
# Wikimedia asks automated clients for a descriptive User-Agent; kept generic (no personal details).
USER_AGENT = "nonsensical-studio/0.1 (history topic research; low volume)"
PAUSE = 1.0  # seconds between requests, to stay well under the rate limit
RETRIES = 4


class WikipediaPageviews:
    """Free, official Wikimedia page-view counts as a measure of public interest.

    Rate limits are handled by backing off; if a page still can't be read, the topic's
    interest is reported as unknown (0 views, flat trend) rather than stopping the research.
    """

    def __init__(self) -> None:
        self._last_call = 0.0

    def _get(self, url: str) -> list[int]:
        for attempt in range(RETRIES):
            wait = PAUSE - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return [item["views"] for item in json.load(resp)["items"]]
            except urllib.error.HTTPError as e:
                if e.code == 404:  # page missing or no views in range
                    return []
                if e.code == 429 and attempt < RETRIES - 1:
                    retry_after = e.headers.get("Retry-After", "")
                    time.sleep(float(retry_after) if retry_after.isdigit() else 2 ** (attempt + 2))
                    continue
                raise
        return []

    def interest(self, wikipedia_title: str) -> tuple[float, float]:
        today = date.today()
        start, end = today - timedelta(days=120), today - timedelta(days=1)
        title = urllib.parse.quote(wikipedia_title.replace(" ", "_"), safe="")
        try:
            views = self._get(f"{API}/{title}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"  wikipedia: no data for {wikipedia_title!r} ({e}); counting interest as unknown", file=sys.stderr)
            return 0.0, 1.0
        recent, before = views[-30:], views[:-30]
        daily = sum(recent) / len(recent) if recent else 0.0
        earlier = sum(before) / len(before) if before else 0.0
        return daily, (daily / earlier if earlier else 1.0)
