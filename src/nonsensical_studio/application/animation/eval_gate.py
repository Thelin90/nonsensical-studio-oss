"""Replay every labelled take through the gate and the judge, and compare with the labels."""

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from nonsensical_studio.application.animation.animate_shots import known_score, known_verdict, people_check
from nonsensical_studio.domain.animation.clip_quality import problems
from nonsensical_studio.domain.animation.takes import caught, eval_table, explicit, labelled, preference_pairs
from nonsensical_studio.ports import ClipJudge, ClipScorer, PeopleDetector, ProjectRepository

REPORT_ONLY = ("people",)  # labels only a report-only check measures: they never turn the gate red


def eval_gate(
    projects: list[ProjectRepository],
    scorer_for: Callable[[ProjectRepository], ClipScorer],
    judge_for: Callable[[ProjectRepository], ClipJudge | None],
    people: PeopleDetector | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Re-run today's metric gate and judge on every labelled take of every project.

    Scores and verdicts are reused when still valid (same metrics, same checks) and logged as "eval" events,
    so a gate change only re-measures what it needs. Returns (the labelled takes with results, preference pairs).
    """
    results, pairs = [], []
    for repo in projects:
        checks, gates = repo.animation_checks(), repo.animation_gates()
        scorer, judge = scorer_for(repo), judge_for(repo)
        for take in labelled(repo.take_events()):
            clip, shot = Path(take["clip"]), take["shot"]
            if not clip.exists():
                continue
            if not repo.shot_path(shot).exists():  # still gone (shots reordered or cut)
                print(f"eval: skipped {clip.name}: shot {shot:02d} has no still any more")
                continue
            score = known_score(take) or scorer.score(clip, repo.shot_path(shot))
            found, shot_checks = problems(score, gates.get(shot)), checks.get(shot, [])
            verdict = known_verdict(take, shot_checks, judge.version if judge else "")
            if judge and not found and verdict is None:
                verdict = judge.judge(clip, repo.shot_path(shot), shot_checks)
            event: dict[str, Any] = {"event": "eval", "clip": str(clip), "shot": shot, "scores": asdict(score),
                                     "problems": found}  # fmt: skip
            if verdict:
                event["judge"] = {**asdict(verdict), "checks": shot_checks, "version": judge.version if judge else ""}
            if (seen := people_check(people, take, clip, repo.shot_path(shot))) is not None:
                event["people"] = seen
            repo.append_take_event(event)
            results.append({**take, **{k: v for k, v in event.items() if k != "event"}, "project": repo.root.name})
        pairs += [{"project": repo.root.name, **p} for p in preference_pairs(repo.take_events())]
    return results, pairs


def report(results: list[dict[str, Any]]) -> tuple[str, bool]:
    """Markdown report and whether the gate is green: every explicitly labelled bad take rejected and every explicitly
    good one passed. Disagreements on implicit labels ('not flagged in review') are listed for the owner to settle,
    labels of a report-only check (REPORT_ONLY) only measure it."""
    unique = list({r["clip"]: r for r in results}.values())
    gated = [r for r in unique if explicit(r) and r["label"] not in REPORT_ONLY]
    table = eval_table(gated)
    lines = ["Explicit labels (review notes, by-eye picks):", "",
             "| label | takes | rejected | result |", "|---|---|---|---|"]  # fmt: skip
    green = True
    for label, row in sorted(table.items()):
        ok = row["rejected"] == 0 if label == "good" else row["rejected"] == row["takes"]
        green &= ok
        lines.append(f"| {label} | {row['takes']} | {row['rejected']} | {'ok' if ok else 'FAIL'} |")
    wrong = [r for r in unique if caught(r) == (r["label"] == "good")]
    for title, rows in (("Wrong calls (gate is red):", [r for r in wrong if r in gated]),
                        ("For the owner to settle (labelled only as 'not flagged'):",
                         [r for r in wrong if not explicit(r)])):  # fmt: skip
        if rows:
            lines += ["", title, ""]
        for r in rows:
            kind = "rejected" if r["label"] == "good" else "passed"
            why = "; ".join(r.get("problems") or []) or (r.get("judge") or {}).get("reasons", "")
            lines.append(f"- {kind}: {r['project']} shot {r['shot']} `{Path(r['clip']).name}` ({r['label']}) {why}")
    implicit = [r for r in unique if not explicit(r)]
    disputed = sum(caught(r) == (r["label"] == "good") for r in implicit)
    lines += ["", f"{len(implicit)} implicit labels, {disputed} disputed."]
    measured = [r for r in unique if explicit(r) and r.get("people") is not None]
    if measured:  # report only: it joins the gate once it agrees with the labels
        hit, good = ([bool(r["people"]) for r in measured if r["label"] == k] for k in ("people", "good"))
        lines.append(f"People check (report only): flags {sum(hit)} of {len(hit)} `people` takes, "
                     f"{sum(good)} of {len(good)} good takes.")  # fmt: skip
    return "\n".join(lines), green
