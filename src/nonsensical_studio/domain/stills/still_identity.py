"""Is the recurring subject the same animal in every still? (owner review: "looks like another animal ... make
sure it is the same breed through all, learned via evals").

Scores come from still_identity_worker.py (OWLv2 crop + DINOv2 cosine to the reference still). Labels are the
owner's notes on stills (projects/<p>/still_labels.jsonl, category "wrong_subject" or "good"). The threshold is
fitted on the labels by `subject.fit_bar`, so each review note moves it.
"""

DEFAULT_THRESHOLD = 0.65  # before any labels: the owner's first "another animal" label scored 0.54


def flagged(identity: dict[int, float | None], threshold: float, reference: int) -> list[int]:
    """Stills whose subject is missing or looks like a different animal, except the reference itself."""
    return sorted(k for k, v in identity.items() if k != reference and (v is None or v < threshold))
