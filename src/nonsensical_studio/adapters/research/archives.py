"""Real pictures of a subject from free open archives, Wikimedia Commons and the Library of Congress: read only,
no keys, one small request at a time. The licence filter is domain/research/references.py."""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from typing import Any

from nonsensical_studio.adapters.research.wikipedia_pageviews import USER_AGENT
from nonsensical_studio.config import COMMONS_API, LOC_PHOTOS

PAGE = 20  # results per request
PAUSE = 1.0  # seconds before each request


def download(url: str) -> bytes:
    time.sleep(PAUSE)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
        return bytes(r.read())


def _json(url: str, params: dict[str, Any]) -> Any:
    return json.loads(download(f"{url}?{urllib.parse.urlencode(params)}"))


def commons(query: str, limit: int) -> list[dict[str, str]]:
    """Files in namespace 6 with their licence and author from extmetadata, HTML tags dropped."""
    answer = _json(COMMONS_API, {
        "action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": min(limit, PAGE), "prop": "imageinfo",
        "iiprop": "url|extmetadata|sha1", "iiextmetadatafilter": "LicenseShortName|License|Artist|Credit",
    })  # fmt: skip
    if "error" in answer:
        raise OSError(f"Commons: {answer['error'].get('info', answer['error'])}")
    out = []
    for page in (answer.get("query") or {}).get("pages") or []:
        info = (page.get("imageinfo") or [{}])[0]
        meta = {
            k: re.sub(r"<[^>]+>", "", str(v.get("value", ""))).strip() for k, v in info.get("extmetadata", {}).items()
        }
        out.append({"url": info.get("url", "").split("?")[0], "archive": "commons", "title": page.get("title", ""),
                    "licence": meta.get("LicenseShortName") or meta.get("License", ""),
                    "credit": meta.get("Artist") or meta.get("Credit", "")})  # fmt: skip
    return out


def loc(query: str, limit: int) -> list[dict[str, str]]:
    """Photos whose rights say no known restrictions or public domain, at their largest size."""
    out = []
    for r in _json(LOC_PHOTOS, {"q": query, "fo": "json", "c": min(limit, PAGE), "at": "results"}).get("results", []):
        item = r.get("item") or {}
        rights = " ".join(str(r.get("rights") or item.get(k) or "") for k in ("rights_information", "rights_advisory"))
        licence = next((n for n in ("no known restrictions", "public domain") if n in rights.lower()), rights[:80])
        if images := [urllib.parse.urljoin(LOC_PHOTOS, u.split("#")[0]) for u in r.get("image_url") or []]:
            out.append({"url": images[-1], "archive": "loc", "title": str(r.get("title", "")), "licence": licence,
                        "credit": "Library of Congress"})  # fmt: skip
    return out


def search(query: str, limit: int) -> list[dict[str, str]]:
    """Both archives in turn; an archive that fails is reported and skipped."""
    found = []
    for archive in (commons, loc):
        try:
            found += archive(query, limit)
        except (OSError, ValueError) as e:
            print(f"gather: {archive.__name__} failed: {e}", file=sys.stderr)
    return found
