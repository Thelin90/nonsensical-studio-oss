"""Packaging lint: the opening, the length, the title and the description (owner's vidIQ review, 2026-12-13).

Our watched Shorts hold 69-125% of their length; we lose viewers before that, at the opening and the packaging.
Breakout Shorts open on the twist, ask a question in 0-3 s and contradict it in 3-6 s, run one steady length
(35-40 s), and their titles tease instead of describe. Warnings, not blocks: the owner decides.
"""

import re
from itertools import accumulate
from typing import Any

MIN_SECONDS, MAX_SECONDS = 33.0, 42.0
MAX_TITLE = 60
CONTRADICTION = re.compile(r"\b(but|yet|one did|it worked|nobody|never|still|until)\b", re.IGNORECASE)
ASSERTS = re.compile(r"\b(actual|actually|real|really|officially|true|truly|literally)\b", re.IGNORECASE)
COUNT = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|\d{1,3})\s+([a-z]+)", re.IGNORECASE)


def opening(sentences: list[tuple[str, float]], first_shot_animated: bool) -> list[str]:
    """sentences: (text, start seconds). Line 1 should ask (or be contradicted by 6 s) and frame 1 must move."""
    found = []
    if not first_shot_animated:
        found.append(
            "opening: shot 1 is a still (or has no motion plan); frame 1 should already show the payoff moving"
        )
    if sentences:
        first = sentences[0][0].strip()
        follow = [t for t, start in sentences[1:] if start <= 6.0]
        if "?" in first[:-1]:
            found.append(f"opening: line 1 goes on after its question ('{first[:60]}'); end line 1 at the '?'")
        elif not first.endswith("?") and not any(CONTRADICTION.search(t) for t in [first, *follow]):
            found.append(f"opening: line 1 states instead of asking ('{first[:60]}'); ask in 0-3 s, contradict by 6 s")
    return found


def length(seconds: float, words_per_second: float = 0.0) -> list[str]:
    """With the pace, the fix is in words: a writer counts words, not seconds."""
    if MIN_SECONDS <= seconds <= MAX_SECONDS:
        return []
    words = (
        f"; write {MIN_SECONDS * words_per_second:.0f}-{MAX_SECONDS * words_per_second:.0f} words in all, "
        f"now {seconds * words_per_second:.0f}"
        if words_per_second
        else ""
    )
    return [f"length: {seconds:.1f} s; keep {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f} s so uploads can be compared{words}"]


def title(text: str, myths: list[dict[str, Any]]) -> list[str]:
    """No hashtags, short, teases (not "This X was ..."), and never asserts a legend as fact."""
    found = []
    if "#" in text:
        found.append("title: hashtags in the title; put them in the description")
    if len(text) > MAX_TITLE:
        found.append(f"title: {len(text)} characters; keep under {MAX_TITLE}")
    if re.match(r"^\s*(this|the)\s+\w+\s+(was|is|who)\b", text, re.IGNORECASE):
        found.append("title: describes the story ('This X was ...'); tease the payoff instead")
    if ASSERTS.search(text):
        for myth in myths:
            if myth.get("verdict") != "legend":
                continue
            words = {w.lower() for w in re.findall(r"[A-Za-z]{6,}", myth.get("claim", ""))}
            hit = sorted(w for w in words if w in text.lower())
            if hit:
                found.append(f"title: states a legend as fact ({', '.join(hit)}): {myth['claim'][:80]}")
    return found


NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def counts(description: str, facts: list[str], where: str = "description") -> list[str]:
    """Every "<number> <noun>" in the description must match the era dossier's facts ("two presidents" vs three):
    the phrase itself, or that many facts naming the noun ("three presidents" = three events naming a president).
    Pass the events' facts, not the myths: a myth's correction quotes the wrong count."""
    text = " ".join(facts).lower()
    found = []
    for n, noun in COUNT.findall(description):
        phrase = f"{n.lower()} {noun.lower()}"
        singular = noun.lower().rstrip("s")
        named = sum(1 for f in facts if re.search(rf"\b{re.escape(singular)}s?\b", f.lower()))
        if phrase not in text and named != NUMBERS.get(n.lower(), int(n) if n.isdigit() else -1):
            found.append(f"{where}: '{n} {noun}' does not match the era dossier ({named} facts name a {singular})")
    return found


def estimate_seconds(text: str, words_per_second: float) -> float:
    """Spoken length of a script at the narrator's measured pace (lesson narrator-pace-measured)."""
    return round(len(text.split()) / words_per_second, 1)


def spoken(narration: list[str], words_per_second: float) -> list[str]:
    """Length and opening of a script at the narrator's pace, before any voice exists."""
    each = [estimate_seconds(line, words_per_second) for line in narration]
    return length(sum(each), words_per_second) + opening(
        list(zip(narration, accumulate(each, initial=0.0), strict=False)), True
    )
