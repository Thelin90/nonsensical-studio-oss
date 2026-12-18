"""Turn the still judge's severe findings into one Qwen-Image-Edit instruction, and decide whether an edit helped
(owner, 2026-12-13: "utilise the models to accurately fix these things"). Pure; the loop lives in main.fix-stills."""

import re

_ISSUE = re.compile(r"\[(\d)\] (\w+): (.*?)(?=; \[\d\] \w+: |$)", re.DOTALL)


def severe_issues(reasons: str, at_least: int = 3) -> list[tuple[str, str]]:
    """(category, what) for every issue the judge rated at_least or more."""
    return [(cat, what.strip()) for sev, cat, what in _ISSUE.findall(reasons) if int(sev) >= at_least]


def instruction(reasons: str, keep: str = "") -> str:
    """One edit instruction from the severe issues: each says where, what and what it should be."""
    fixes = [what for cat, what in severe_issues(reasons) if cat != "caption_mismatch"] + [
        what for cat, what in severe_issues(reasons) if cat == "caption_mismatch"
    ]
    numbered = " ".join(f"{n}) {w}" for n, w in enumerate(fixes, start=1))
    return f"Fix these problems in picture 1: {numbered} Keep everything else exactly the same{keep}."


def needs_reference(reasons: str) -> bool:
    """A different-looking animal or person is fixed against an approved picture of them (Qwen extra image)."""
    return any(cat in ("wrong_subject", "wrong_person") for cat, _ in severe_issues(reasons))


def better(before: list[str], after: list[str]) -> bool:
    """Keep an edit only if it removes severe categories without adding new ones."""
    return set(after) < set(before) or (not after and bool(before))
