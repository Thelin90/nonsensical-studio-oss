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
        "Mike shot 5: 'stands upright' made the headless body swell and rise out of the crate",
    ),
    Rule(
        r"\b(exactly the same|stays? (still|exactly)|does not move|motionless)\b",
        "frozen",
        "Mike shot 8: 'stays exactly the same shape' froze the whole shot; give someone a small action",
    ),
    Rule(
        r"\b(crowd|throng|mob)\b",
        "limb_loss",
        "Mike shot 18: crowds melt and lose limbs; use a few people near the camera, moving in place",
    ),
    Rule(
        r"\b(embrac\w*|hug\w*|pats?|patting|strok\w*|holds? the (white )?(feathered )?figure|touch\w*)\b",
        "shape_change",
        "Mike shot 8 (pass 1): a hand on the subject blends the two and the body morphs",
    ),
    Rule(
        r"\b(bird|rooster|hen|chicken)\b",
        "head_regrowth",
        "Mike: naming the animal brings its head back; say 'the white feathered figure'",
    ),
    Rule(
        r"\b(drawing|illustration|diagram|sketch)\b", "intruder", "Mike shot 11: 'drawing' brings in a hand with a pen"
    ),
    Rule(r"\bcamera flash\b", "intruder", "Mike shot 13: 'camera flash' brings in a modern photographer"),
    Rule(r"\b(steam|smoke|vapou?r)\b", "steam", "Mike shot 9: steam attaches to the nearest opening (the neck)"),
    Rule(
        r"\b(wind\w*|gusts?|breeze|blow\w*|dust storm)\b",
        "chaos",
        "Mike shot 1 (2026-12-10): wind made the whole ground stream as if blown; move one thing instead",
    ),
    Rule(r"\bturns? (around|round)\b", "limb_loss", "Mike shot 1: turning around gives three legs"),
    Rule(
        r"\b(squeez\w*|pours?|feeds?|drips?)\b",
        "missing_action",
        "Mike shot 9: Wan will not move a tool to its target; the still must already show it at the target",
    ),
]


ADVICE_ONLY = {"missing_action"}  # fine once the still is set up for the action; a reminder, never a refusal


def lint(prompt: str, headless: bool = False) -> list[tuple[str, str]]:
    """(category, warning) for each known risk in a motion prompt. Animal words only matter for headless subjects."""
    found = []
    for rule in RULES:
        if rule.category == "head_regrowth" and not headless:
            continue
        match = re.search(rule.pattern, prompt, re.IGNORECASE)
        if match:
            found.append((rule.category, f'"{match.group(0)}" -> {rule.category}: {rule.why}'))
    return found


def blocking(prompt: str, headless: bool = False) -> list[str]:
    """The warnings that stop `animate` (every risk except advice)."""
    return [w for c, w in lint(prompt, headless) if c not in ADVICE_ONLY]


def drop_risky_clauses(prompt: str, headless: bool = False) -> str:
    """The prompt without the comma or "and" clauses that trip a blocking rule ("..., and a flag ripples in the
    breeze" -> "..."), or "" when nothing safe is left."""
    clauses = re.split(r",\s*(?:and\s+|while\s+)?|;\s*", prompt.rstrip(". "))
    kept = [c for c in clauses if c.strip() and not blocking(c, headless)]
    return ", ".join(kept) + "." if kept and len(kept[0].split()) > 3 else ""


def drop_avoided(prompt: str, avoid: list[str]) -> str:
    """The prompt without clauses naming a word the subject's traits rule out of motion (refs/subject.yaml
    `avoid_in_motion`): "stub tail wags once" grew a long tail although a lesson said to leave the tail out."""
    clauses = re.split(r",\s*(?:and\s+|while\s+)?|;\s*", prompt.rstrip(". "))
    kept = [c for c in clauses if c.strip() and not any(w.lower() in c.lower() for w in avoid)]
    return ", ".join(kept) + "." if kept else prompt
