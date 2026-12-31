"""Real pictures of a real subject into refs/real/, one sources.jsonl row each (url, archive, licence, sha256)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from nonsensical_studio.domain.research.references import file_name, fresh, not_gathered
from nonsensical_studio.ports import ArchiveSearch, Download


def gather_references(root: Path, query: str, real: bool | None, search: ArchiveSearch, download: Download,
                      licences: str, limit: int = 30) -> str:  # fmt: skip
    """Up to `limit` new pictures; a url or sha256 already in sources.jsonl is skipped, so a rerun only adds."""
    if why := not_gathered(real, query):
        return f"no real pictures: {why}"
    out = root / "refs" / "real"
    out.mkdir(parents=True, exist_ok=True)
    log = out / "sources.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []
    shas, saved = {r["sha256"] for r in rows}, 0
    for pic in fresh(search(query, limit), rows, licences):
        try:
            data = download(pic["url"])
        except OSError as e:
            print(f"gather: {pic['url']}: {e}")
            continue
        if (sha := hashlib.sha256(data).hexdigest()) in shas:
            continue
        (out / file_name(sha, pic["url"])).write_bytes(data)
        with log.open("a") as f:
            f.write(json.dumps(pic | {"sha256": sha, "fetched_at": datetime.now(UTC).isoformat(timespec="seconds")}))
            f.write("\n")
        shas, saved = shas | {sha}, saved + 1
        if saved == limit:
            break
    return f"{saved} new real pictures of {query!r} in refs/real/ ({len(shas)} in all)"
