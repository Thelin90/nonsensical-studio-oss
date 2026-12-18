"""Context windows for the thinker and the judge (docs/data-lake.md, "A context window is built").

Four ways a long context fails, and the fix each function here applies:
  poisoning   -> validate: only confirmed (owner) labels become examples
  distraction -> compact: a shot's history is one summary line, not every retry
  confusion   -> curate: only lessons whose tags match the shot, capped
  clash       -> prune: only current versions reach the window (the feature store is SCD1)
"""

import hashlib
import json
import re
from collections import Counter
from typing import Any

Row = dict[str, Any]

MAX_LESSONS = 8
MAX_LESSON_CHARS = 1500
MAX_BAD, MAX_GOOD = 2, 1

# tag -> words in the narration line, the motion prompt, the checks or the project rules that signal it
TAG_WORDS = {
    "fragile_subject": r"headless|fragile|must keep|never grows?",
    "container": r"\b(crate|box|basket|nest|cage)\b",
    "crowd": r"\b(crowd|people|townsfolk|audience|spectators)\b",
    "tool_to_target": r"\b(eyedropper|dropper|syringe|feeds?|pours?|squeez\w*)\b",
    "person_near_camera": r"\b(farmer|man|woman|men|women|boy|girl|wife|husband|mother|father|showman)\b",
    "photo": r"\b(photo\w*|photographer|posing|portrait|magazine)\b",  # not "camera": every prompt has a push-in
    "chart": r"\b(chart|map|newspaper|poster|sign)\b",
    "walking": r"\b(walk\w*|steps?|struts?|weight)\b",
}


def shot_tags(*texts: str) -> list[str]:
    """Tags for a shot, from plain keyword rules over its texts (narration, prompt, checks, project rules)."""
    blob = " ".join(texts).lower()
    return sorted(tag for tag, pattern in TAG_WORDS.items() if re.search(pattern, blob))


def select_lessons(lessons: list[Row], tags: list[str], role: str) -> list[Row]:
    """Curate: active lessons for this role; untagged (global) lessons first, then by tag overlap; capped."""
    mine = [x for x in lessons if x.get("status", "active") == "active" and role in x.get("roles", [])]
    scored = [(len(set(x.get("tags", [])) & set(tags)), x) for x in mine]
    picked = [x for n, x in scored if not x.get("tags")] + [
        x for n, x in sorted(scored, key=lambda p: -p[0]) if x.get("tags") and n > 0
    ]
    out: list[Row] = []
    chars = 0
    for lesson in picked:
        size = len(lesson["rule"])
        if len(out) >= MAX_LESSONS or chars + size > MAX_LESSON_CHARS:
            break
        out.append(lesson)
        chars += size
    return out


def judge_rules(lessons: list[Row], role: str = "judge") -> list[str]:
    """Every active lesson's severity rule for a judge role ("judge" for takes, "still-judge" for stills), from
    every run: the judge gets all of them (they are short)."""
    return [
        x["severity_rule"].strip()
        for x in lessons
        if x.get("status", "active") == "active" and role in x.get("roles", []) and x.get("severity_rule")
    ]


def role_rules(lessons: list[Row], role: str) -> list[str]:
    """Every active lesson's rule for a planning role ("thinker", "script"): the thinker got only CLAUDE.md's
    animation section until 2026-12-13, so 33 thinker lessons (FLUX looks, era, openings) never reached it."""
    return [x["rule"].strip() for x in lessons if x.get("status", "active") == "active" and role in x.get("roles", [])]


def select_exemplars(labels: list[Row], shot_id: str, exclude: str = "") -> list[Row]:
    """Validate + curate: confirmed labels of this shot only, never the video being judged (leave-one-out).

    labels: rows {entity_id, shot_id, label, note, status, sheet_uri}. Returns up to 2 bad and 1 good.
    """
    mine = [r for r in labels if r["shot_id"] == shot_id and r["status"] == "confirmed" and r["entity_id"] != exclude]
    mine = [r for r in mine if r.get("sheet_uri")]
    bad = [r for r in mine if r["label"] != "good"][:MAX_BAD]
    good = [r for r in mine if r["label"] == "good"][:MAX_GOOD]
    return bad + good


def shot_summary(takes: list[Row]) -> str:
    """Compact: one line for a shot's whole history (takes: rows {problems, judge_categories, label, note, by})."""
    if not takes:
        return "no takes yet"
    fails: Counter[str] = Counter()
    for t in takes:
        for p in t.get("problems") or []:
            fails[p.split(" (")[0]] += 1
        for c in t.get("judge_categories") or []:
            fails[f"judge: {c}"] += 1
    notes = [t["note"] for t in takes if t.get("by") == "human" and t.get("note")]
    parts = [f"{len(takes)} takes"]
    if fails:
        parts.append("failures: " + ", ".join(f"{k} x{v}" for k, v in fails.most_common(4)))
    if notes:
        parts.append(f'owner: "{notes[-1]}"')
    return "; ".join(parts)


def version(*parts: Any) -> str:
    """A short content hash: the same inputs always give the same version (feature groups, prompts)."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]
