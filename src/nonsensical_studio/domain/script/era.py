"""The era dossier: what a story's time and place really looked like, with a source on every entry.

Every topic gets one (`just era <topic>` -> projects/<topic>/era.json) before the script and the pictures. The script
ties each line to dated events, the picture prompts get the matching cues, and the judges check pictures against it.

Shape (keys the pipeline reads):
{
  "topic": str, "period": str, "country": str,
  "events": [{"id": str, "date": str, "place": str, "people": [str], "fact": str,
              "certainty": "documented" | "reported" | "legend", "sources": [url]}],
  "characters": [{"name": str, "kind": "person" | "animal", "role": str, "look": str, "sources": [url]}],
  "places": [{"name": str, "date": str, "show": [str], "never": [str], "sources": [url]}],
  "dress": [{"who": str, "date": str, "show": [str], "never": [str], "sources": [url]}],
  "mood": [{"where": str, "show": [str], "sources": [url]}],
  "world": [{"date": str, "event": str, "sources": [url]}],
  "myths": [{"claim": str, "verdict": "true" | "reported" | "legend" | "false", "say": str, "sources": [url]}],
  "never": [str],
  "lines": {"<narration line number>": [event id, ...]},
  "read": [url]  (added by the code: the pages the model was given; every source must be one of them)
}
"""

import re
from typing import Any

SECTIONS = ("events", "characters", "places", "dress", "mood", "myths")
CERTAINTY = ("documented", "reported", "legend")


def problems(era: dict[str, Any], line_count: int = 0) -> list[str]:
    """What is missing or unsourced in a dossier; empty means usable. With line_count, every narration line must
    point at a sourced event (the fact eval)."""
    out = [f"no {s}" for s in SECTIONS if not era.get(s)]
    for section in SECTIONS:
        for item in era.get(section) or []:
            if not item.get("sources"):
                label = item.get("id") or item.get("name") or item.get("who") or item.get("claim") or item.get("where")
                out.append(f"{section}: {label!r} has no source")
    if read := set(era.get("read") or []):  # a source the model was never given is made up
        for section in SECTIONS:
            for item in era.get(section) or []:
                label = item.get("id") or item.get("name") or item.get("who") or item.get("claim") or item.get("where")
                out += [f"{section}: {label!r} cites a page that was not read: {u}" for u in item.get("sources") or []
                        if u not in read]  # fmt: skip
    ids = {e.get("id") for e in era.get("events") or []}
    for e in era.get("events") or []:
        if e.get("certainty") not in CERTAINTY:
            out.append(f"events: {e.get('id')!r} certainty must be one of {CERTAINTY}")
    lines = era.get("lines") or {}
    for n in range(1, line_count + 1):
        linked = lines.get(str(n)) or []
        if not linked:
            out.append(f"line {n} is tied to no event (every line needs a sourced fact)")
        out += [f"line {n}: unknown event {i!r}" for i in linked if i not in ids]
    return out


def _matches(item: dict[str, Any], names: set[str], places: set[str]) -> bool:
    who, place = (item.get("who") or item.get("name") or "").lower(), (item.get("where") or "").lower()
    return any(n in who or who in n for n in names if n and who) or any(p in place for p in places if p)


def line_brief(era: dict[str, Any], line: int) -> dict[str, list[str]]:
    """The era cues for one narration line: what must show, what must never show, and the facts behind it."""
    events = [e for e in era.get("events") or [] if e.get("id") in (era.get("lines") or {}).get(str(line), [])]
    names = {p.lower() for e in events for p in e.get("people") or []}
    places = {(e.get("place") or "").lower() for e in events}
    show: list[str] = []
    never: list[str] = list(era.get("never") or [])
    for c in era.get("characters") or []:
        if c.get("name", "").lower() in names:
            show.append(f"{c['name']}: {c.get('look', '')}")
    for p in era.get("places") or []:
        if any(p.get("name", "").lower() in pl or pl in p.get("name", "").lower() for pl in places if pl):
            show += p.get("show") or []
            never += p.get("never") or []
    for d in era.get("dress") or []:
        show += d.get("show") or []
        never += d.get("never") or []
    for m in era.get("mood") or []:
        if any(m.get("where", "").lower() in pl or pl in m.get("where", "").lower() for pl in places if pl):
            show += m.get("show") or []
    facts = [f"{e.get('date', '')}: {e.get('fact', '')} ({e.get('certainty', '')})" for e in events]
    return {"facts": facts, "show": list(dict.fromkeys(show)), "never": list(dict.fromkeys(never))}


def brief_text(brief: dict[str, list[str]]) -> str:
    """A line's era brief as plain text for a judge or thinker prompt."""
    parts = []
    for key, title in (("facts", "Facts"), ("show", "Period-correct details"), ("never", "Never show")):
        if brief.get(key):
            parts.append(f"{title}:\n" + "\n".join(f"- {x}" for x in brief[key]))
    return "\n".join(parts) or "-"


def overview(era: dict[str, Any]) -> dict[str, list[str]]:
    """Era cues for a picture whose line is not in today's script (an owner-labelled old still): every place,
    dress and global never-show rule, so the judge can still see a wrong country, uniform or insignia."""
    show: list[str] = [f"{c['name']}: {c.get('look', '')}" for c in era.get("characters") or [] if c.get("look")]
    never: list[str] = list(era.get("never") or [])
    for section in ("places", "dress"):
        for item in era.get(section) or []:
            name = item.get("name") or item.get("who") or ""
            show += [f"{name}: {x}" for x in item.get("show") or []]
            never += [f"{name}: {x}" for x in item.get("never") or []]
    return {"facts": [], "show": show, "never": never}


HEDGES = re.compile(r"\b(legend|story goes|they say|reportedly|said to|supposedly|so the story|allegedly)\b", re.I)


def unhedged(era: dict[str, Any], narration: list[str]) -> list[str]:
    """Lines that state a legend as fact: tied only to events of certainty 'legend' and with no hedge ('the story
    goes', 'they say', 'legend says'). A question is not a claim. Stubby v3 draft (2026-12-13) said 'Caught by an
    officer, Stubby saluted.' although the dossier calls the salute legend."""
    events = {e.get("id"): e for e in era.get("events") or []}
    out = []
    for n, line in enumerate(narration, start=1):
        linked = [events[i] for i in (era.get("lines") or {}).get(str(n), []) if i in events]
        legend = linked and all(e.get("certainty") == "legend" for e in linked)
        if legend and not line.rstrip().endswith("?") and not HEDGES.search(line):
            out.append(f"line {n} states a legend as fact, add 'the story goes' or 'they say': {line[:60]!r}")
    return out
