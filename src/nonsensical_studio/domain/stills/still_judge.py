"""Rules for judging stills before animation (owner review of Stubby, 2026-12-13): the picture must show its
narration line, in the right era and place, with the right people. Pure functions; the model call is an adapter."""

from typing import Any

from nonsensical_studio.models.animation.verdict import Verdict

STILL_CATEGORIES = (
    "good",
    "caption_mismatch",
    "period_wrong",
    "wrong_place",
    "wrong_person",
    "wrong_subject",
    "too_clean",
    "fused_figures",
    "fake_signature",
)
SEVERE = 3


def verdict(answer: dict[str, Any]) -> Verdict:
    """A judge answer -> Verdict: severity 3 in any known category blocks the still."""
    issues = [i for i in answer.get("issues", []) if i.get("category") in STILL_CATEGORIES[1:]]
    severe = [i for i in issues if int(i.get("severity", 3)) >= SEVERE]
    reasons = "; ".join(f"[{i.get('severity')}] {i['category']}: {i.get('what', '')}" for i in issues)
    return Verdict(not severe, sorted({i["category"] for i in severe}), reasons)


def eval_still_judge(labels: list[dict[str, Any]], verdicts: dict[str, Verdict]) -> dict[str, Any]:
    """Owner still labels (by sha) vs the judge's verdicts: recall on faults, false alarms on good stills.

    A fault label counts as caught when the judge blocks that still (any category: the owner's category and the
    judge's often differ for the same problem, e.g. red armbands = period_wrong or wrong_person)."""
    rows = []
    for label in labels:
        v = verdicts.get(label["sha"])
        if v is None:
            continue
        bad = label["category"] != "good"
        rows.append({**label, "blocked": not v.passed, "ok": (not v.passed) == bad, "judge": v.reasons})
    faults = [r for r in rows if r["category"] != "good"]
    goods = [r for r in rows if r["category"] == "good"]
    return {
        "rows": rows,
        "caught": sum(r["blocked"] for r in faults),
        "faults": len(faults),
        "false_alarms": sum(r["blocked"] for r in goods),
        "goods": len(goods),
    }
