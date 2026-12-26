"""Lessons from real takes, turned into rules checked before any GPU time is spent (see CLAUDE.md)."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    pattern: str  # regex, matched case-insensitively against the motion prompt
    category: str  # what goes wrong (domain.animation.takes.CATEGORIES)
    why: str  # the take that taught us


RULES = [
    Rule(
        r"\b(stands? upright|rises?|rising|stretch\w*|grows?)\b",
        "shape_change",
        "'stands upright' made the subject's body swell and rise out of its container",
    ),
    Rule(
        r"\b(exactly the same|stays? (still|exactly)|does not move|motionless)\b",
        "frozen",
        "'stays exactly the same shape' froze the whole shot; give someone a small action",
    ),
    Rule(
        r"\b(crowd|throng|mob)\b",
        "limb_loss",
        "crowds melt and lose limbs; use a few people near the camera, moving in place",
    ),
    Rule(
        r"\b(embrac\w*|hug\w*|pats?|patting|strok\w*|holds? the (white )?figure|touch\w*)\b",
        "shape_change",
        "a hand on the subject blends the two and the body morphs",
    ),
    Rule(
        r"\b(animal|bird|hen|dog|cat|horse|cow|pig|goat|sheep)s?\b",
        "head_regrowth",
        "naming the animal grows its missing body part back; describe it by its look ('the white figure')",
    ),
    Rule(r"\b(drawing|illustration|diagram|sketch)\b", "intruder", "'drawing' brings in a hand with a pen"),
    Rule(r"\bcamera flash\b", "intruder", "'camera flash' brings in a modern photographer"),
    Rule(r"\b(steam|smoke|vapou?r)\b", "steam", "steam attaches to the nearest opening"),
    Rule(
        r"\b(wind\w*|gusts?|breeze|blow\w*|dust storm)\b",
        "chaos",
        "wind made the whole ground stream as if blown; move one thing instead",
    ),
    Rule(
        r"\b(kick\w* up|puffs? of|clouds? of|bursts? of|sprays? of) (dust|dirt|sand|mud|sparks)\b|\bdebris\b",
        "chaos",
        "'a paw kicking up a puff of dust' burst a cloud from the ground where nothing touched it; no particles",
    ),
    Rule(
        r"\b(pins?|pinning|ties?|tying|buckles?|fastens?|hands? (over|him|her)|gives?)\b",
        "unnatural_hands",
        "'pins the medal' left the medal in the air, then the hand on the subject's face: have the still show it done",
    ),
    Rule(r"\bturns? (around|round)\b", "limb_loss", "turning around gives three legs"),
    Rule(
        r"\b(squeez\w*|pours?|feeds?|drips?)\b",
        "missing_action",
        "Wan will not move a tool to its target; the still must already show it at the target",
    ),
]


ADVICE_ONLY = {"missing_action"}  # fine once the still is set up for the action; a reminder, never a refusal


def missing_part(notes: str) -> str:
    """The body part the judge notes say the subject is missing ("missing his head" -> "head"), or "" for none."""
    found = re.search(r"\bmissing (?:(?:his|her|its|their|a|an|the) )?(\w+)", notes, re.IGNORECASE)
    return found.group(1).lower() if found else ""


def lint(prompt: str, part: str = "") -> list[tuple[str, str]]:
    """(category, warning) for each known risk in a motion prompt. Animal words matter only when a part is missing."""
    found = []
    for rule in RULES:
        if rule.category == "head_regrowth" and not part:
            continue
        match = re.search(rule.pattern, prompt, re.IGNORECASE)
        if match:
            found.append((rule.category, f'"{match.group(0)}" -> {rule.category}: {rule.why}'))
    return found


def blocking(prompt: str, part: str = "") -> list[str]:
    """The warnings that stop `animate` (every risk except advice)."""
    return [w for c, w in lint(prompt, part) if c not in ADVICE_ONLY]


def drop_risky_clauses(prompt: str, part: str = "") -> str:
    """The prompt without the comma or "and" clauses that trip a blocking rule ("..., and a flag ripples in the
    breeze" -> "..."), or "" when nothing safe is left."""
    clauses = re.split(r",\s*(?:and\s+|while\s+)?|;\s*", prompt.rstrip(". "))
    kept = [c for c in clauses if c.strip() and not blocking(c, part)]
    return ", ".join(kept) + "." if kept and len(kept[0].split()) > 3 else ""


def drop_avoided(prompt: str, avoid: list[str]) -> str:
    """The prompt without clauses naming a word the subject's traits rule out of motion (refs/subject.yaml
    `avoid_in_motion`): "short tail wags once" grew a long tail although a lesson said to leave the tail out."""
    clauses = re.split(r",\s*(?:and\s+|while\s+)?|;\s*", prompt.rstrip(". "))
    kept = [c for c in clauses if c.strip() and not any(w.lower() in c.lower() for w in avoid)]
    return ", ".join(kept) + "." if kept else prompt
