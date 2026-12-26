"""Judge every still against its narration line and the era dossier before animating (cached by image + judge
version), and measure the judge against the owner's still labels."""

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Protocol

from nonsensical_studio.domain.script.era import brief_text, line_brief, overview
from nonsensical_studio.models.animation.verdict import Verdict

_LOCK = threading.Lock()  # --tries judges 4 stills at a time; cache writes take turns


class StillJudge(Protocol):
    version: str

    def judge(self, still: Path, line: str, era: str) -> Verdict: ...


def sha(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]


def _load(cache: Path) -> dict[str, Any]:
    return json.loads(cache.read_text()) if cache.exists() else {}


def judge_stills(
    stills: dict[int, Path], lines: list[str], era: dict[str, Any], judge: StillJudge, cache: Path
) -> dict[int, tuple[str, Verdict]]:
    """shot -> (sha, verdict). cache: still_verdicts.json {sha|version: verdict}."""
    seen, out = _load(cache), {}
    for shot, still in sorted(stills.items()):
        key = f"{sha(still)}|{judge.version}"
        if key not in seen:
            line = lines[shot - 1] if 0 < shot <= len(lines) else ""
            v = judge.judge(still, line, brief_text(line_brief(era, shot)))
            seen[key] = {"passed": v.passed, "categories": v.categories, "reasons": v.reasons, "shot": shot}
            with _LOCK:
                cache.write_text(json.dumps(_load(cache) | {key: seen[key]}, indent=1))
        out[shot] = (sha(still), Verdict(seen[key]["passed"], seen[key]["categories"], seen[key]["reasons"]))
    return out


def judge_labelled(
    labels: list[dict[str, Any]], folder: Path, era: dict[str, Any], judge: StillJudge, cache: Path
) -> dict[str, Verdict]:
    """Judge each owner-labelled still (kept by sha in still_labels/) with the line it was made for."""
    seen, out = _load(cache), {}
    for e in labels:
        key = f"{e['sha']}|{judge.version}|label"
        if key not in seen:
            try:
                v = judge.judge(folder / f"{e['sha']}.png", e.get("line", ""), brief_text(overview(era)))
            except ValueError as err:  # an unreadable answer skips this still, never the whole eval
                print(f"  could not judge label {e['sha']}: {err}")
                continue
            seen[key] = {"passed": v.passed, "categories": v.categories, "reasons": v.reasons, "shot": e["shot"]}
            cache.write_text(json.dumps(seen, indent=1))
        out[e["sha"]] = Verdict(seen[key]["passed"], seen[key]["categories"], seen[key]["reasons"])
    return out
