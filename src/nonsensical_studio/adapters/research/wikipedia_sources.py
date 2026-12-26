"""The sources an era dossier may cite: a Wikipedia article, the linked articles it mentions most, and their
Wikidata dates. Free and keyless (MediaWiki and Wikidata APIs). The model reads only what this fetched, so every
source in the dossier is a page that was really read (replaces Claude's web search)."""

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from nonsensical_studio.adapters.research.wikipedia_pageviews import USER_AGENT

WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
MAIN_CHARS = 14000  # the story's own article; with the linked intros this stays inside the model's context
LINKED_CHARS = 1500  # the opening of each linked article
MAX_LINKED = 8
# Life and event dates only: "founded" (P571) gave a country every date back to 481 AD, which is noise here.
DATES = {"P569": "born", "P570": "died", "P580": "start", "P582": "end", "P585": "date"}


@dataclass(frozen=True)
class Source:
    url: str
    title: str
    text: str


def _get(api: str, params: dict[str, Any], waits: tuple[int, ...] = (20, 60, 180)) -> dict[str, Any]:
    """One API call; a rate limit ("try again later") is waited out, then retried."""
    query = urllib.parse.urlencode(params | {"format": "json", "formatversion": 2})
    req = urllib.request.Request(f"{api}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        answer = dict(json.load(r))
    if waits and "try again later" in str(answer.get("error", "")):
        time.sleep(waits[0])
        return _get(api, params, waits[1:])
    if "error" in answer or "query" not in answer and params.get("action") == "query":
        raise RuntimeError(f"Wikipedia API: {answer.get('error', answer)}"[:300])
    return answer


def page_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def most_mentioned(text: str, titles: list[str], n: int) -> list[str]:
    """The linked titles the article mentions most often (ties: first mentioned), skipping lists and dates."""
    counts = {}
    for t in titles:
        if t.startswith("List of") or re.fullmatch(r"[\d\s]+|\w+ \d+", t):
            continue
        hits = [m.start() for m in re.finditer(re.escape(t), text)]
        if hits:
            counts[t] = (-len(hits), hits[0])
    return sorted(counts, key=lambda t: counts[t])[:n]


def wikidata_dates(claims: dict[str, Any]) -> list[str]:
    """'born 1900', 'died 1928-03-16': the date claims of one Wikidata item, cut to their stated precision."""
    out = []
    for prop, word in DATES.items():
        for claim in claims.get(prop) or []:
            value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
            precision, time = value.get("precision", 11), value.get("time", "").lstrip("+")
            if time and precision >= 8:  # 8 decade, 9 year, 10 month, 11 day; coarser is no use for a story
                out.append(f"{word} {time[:3] + '0s' if precision == 8 else time[: {9: 4, 10: 7}.get(precision, 10)]}")
    return out


def fetch(title: str, linked: int = MAX_LINKED) -> list[Source]:
    """The article, then up to `linked` of its most-mentioned linked articles (opening only), then Wikidata dates."""
    query = {"action": "query", "redirects": 1, "explaintext": 1, "ppprop": "wikibase_item"}
    main = _get(
        WIKIPEDIA, query | {"titles": title, "prop": "extracts|links|pageprops", "plnamespace": 0, "pllimit": "max"}
    )
    page = main["query"]["pages"][0]
    if page.get("missing"):  # a topic slug ("some-ship-cat") is no title: take Wikipedia's best search hit
        hits = _get(WIKIPEDIA, {"action": "query", "list": "search", "srsearch": title.replace("-", " "), "srlimit": 1})
        if not (found := hits["query"]["search"]) or found[0]["title"] == title:
            raise ValueError(f"no Wikipedia article for {title!r}: pass the exact title with --wikipedia")
        return fetch(found[0]["title"], linked)
    text = page.get("extract", "")
    picked = most_mentioned(text, [x["title"] for x in page.get("links") or []], linked)
    pages = [page]
    if picked:
        more = _get(WIKIPEDIA, query | {"titles": "|".join(picked), "prop": "extracts|pageprops", "exintro": 1,
                                        "exlimit": "max"})  # fmt: skip
        order = {t: i for i, t in enumerate(picked)}
        pages += sorted(
            (p for p in more["query"]["pages"] if not p.get("missing")), key=lambda p: order.get(p["title"], len(order))
        )
    sources = [Source(page_url(page["title"]), page["title"], text[:MAIN_CHARS])]
    sources += [Source(page_url(p["title"]), p["title"], p.get("extract", "")[:LINKED_CHARS]) for p in pages[1:]]
    items: dict[str, str] = {}
    for p in pages:
        if qid := (p.get("pageprops") or {}).get("wikibase_item"):
            items[qid] = p["title"]
    if items:
        found = _get(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(items), "props": "claims"})
        for qid, entity in (found.get("entities") or {}).items():
            if dates := wikidata_dates(entity.get("claims") or {}):
                url = f"https://www.wikidata.org/wiki/{qid}"
                sources.append(Source(url, f"{items[qid]} (Wikidata)", "; ".join(dates)))
    return sources
