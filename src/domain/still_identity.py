"""Is the recurring subject the same animal in every still? (owner review of Stubby, 2026-12-12: "1:08 looks like
another dog ... make sure it is the same dog breed through all, learned via evals").

Scores come from still_identity_worker.py (OWLv2 crop + DINOv2 cosine to the reference still). Labels are the
owner's notes on stills (projects/<p>/still_labels.jsonl, category "wrong_subject" or "good"). The threshold is
learned from the labels of every project, so each review note moves it.
"""

from typing import Any

DEFAULT_THRESHOLD = 0.65  # before any labels: from Stubby, where the owner's "another dog" scored 0.54


def learn_threshold(scored_labels: list[tuple[float, str]]) -> float:
    """Midpoint between the best-scoring wrong subject and the worst-scoring good one; if they overlap, sit just
    above every wrong subject (missing a different animal is worse than re-editing a fine still)."""
    bad = [s for s, label in scored_labels if label == "wrong_subject"]
    good = [s for s, label in scored_labels if label == "good"]
    if not bad:
        return DEFAULT_THRESHOLD
    if good and min(good) > max(bad):
        return round((min(good) + max(bad)) / 2, 4)
    return round(max(bad) + 0.01, 4)


def flagged(identity: dict[int, float | None], threshold: float, reference: int) -> list[int]:
    """Stills whose subject is missing or looks like a different animal, except the reference itself."""
    return sorted(k for k, v in identity.items() if k != reference and (v is None or v < threshold))


def eval_rows(identity: dict[int, float | None], labels: dict[int, str], threshold: float) -> list[dict[str, Any]]:
    """Each labelled still: was it called right at this threshold?"""
    rows = []
    for shot, label in sorted(labels.items()):
        score = identity.get(shot)
        caught = score is None or score < threshold
        rows.append({"shot": shot, "label": label, "identity": score, "ok": caught == (label == "wrong_subject")})
    return rows
