"""Context windows for the thinker and the judge (docs/data-lake.md, "A context window is built").

Only active lessons for the role reach a window, and a shot's history is one summary line, not every retry."""

import hashlib
import json
import re
from collections import Counter
from typing import Any

Row = dict[str, Any]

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


def _active(lessons: list[Row], role: str) -> list[Row]:
    return [x for x in lessons if x.get("status", "active") == "active" and role in x.get("roles", [])]


def judge_rules(lessons: list[Row], role: str = "judge") -> list[str]:
    """Every active lesson's severity rule for a judge role ("judge" for takes, "still-judge" for stills), from
    every run: the judge gets all of them (they are short)."""
    return [x["severity_rule"].strip() for x in _active(lessons, role) if x.get("severity_rule")]


def role_rules(lessons: list[Row], role: str) -> list[str]:
    """Every active lesson's rule for a planning role ("thinker", "script"): the thinker got only CLAUDE.md's
    animation section until 2026-12-13, so 33 thinker lessons (FLUX looks, era, openings) never reached it."""
    return [x["rule"].strip() for x in _active(lessons, role)]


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
