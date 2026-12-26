"""The machine's produce and review steps: voice, stills, the per-shot agent, render and thumbnail, then the queue.
Work whose output is newer than its input is skipped, so a killed run resumes where it stopped."""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

from nonsensical_studio.application.stills.edit_shots import keep
from nonsensical_studio.domain.animation.takes import to_redo
from nonsensical_studio.ports import MachineStore, ProjectRepository, Step

Work = Callable[[], object]
Agent = Callable[[list[int]], list[int]]  # shots to run ([] = every shot) -> the shots it left open


def fresh(outputs: list[Path], inputs: list[Path]) -> bool:
    """Every output exists and is at least as new as every input."""
    newest = max((p.stat().st_mtime for p in inputs if p.exists()), default=0.0)
    return all(p.exists() and p.stat().st_mtime >= newest for p in outputs)


def _sha(line: str) -> str:
    return hashlib.sha1(line.encode()).hexdigest()[:12]


def _stale_stills(repo: ProjectRepository) -> list[Path]:
    """Stills to draw: missing, or drawn from another line (shots/NN.prompt holds its hash). With no record yet, a
    still newer than prompts.txt is up to date. A shot whose animate.json entry has `keep` is never redrawn."""
    spec = json.loads(p.read_text()) if (p := repo.root / "animate.json").exists() else {}
    stale = []
    for i, line in enumerate(repo.load_script().prompts, start=1):
        still, record = repo.shot_path(i), repo.shot_path(i).with_suffix(".prompt")
        if record.exists():
            changed = record.read_text() != _sha(line) or not still.exists()
        else:
            changed = not fresh([still], [repo.root / "prompts.txt"])
        entry = spec.get(str(i))
        if changed and still.exists() and isinstance(entry, dict) and entry.get("keep"):
            print(f"shot {i:02d}: its line changed, the owner kept it: not redrawn")
        elif changed:
            stale.append(still)
    return stale


def produce(repo: ProjectRepository, voice: Work, stills: Work, render: Work, thumbnail: Work,
            agent: Agent | None = None, report: Path = Path("open.md")) -> list[int]:  # fmt: skip
    """Make the Short and return its open shots. The agent runs every shot first, then only the shots its report
    left open and those whose picked take has a fault label."""
    root, n = repo.root, len(repo.load_script().prompts)
    stills_ = [repo.shot_path(i) for i in range(1, n + 1)]
    if not fresh([repo.voice_path()], [root / "narration.txt"]):
        voice()
    if stale := _stale_stills(repo):
        for still in stale:
            keep(still)  # a reworded line: the old still moves aside and is drawn again
        stills()
    for i, line in enumerate(repo.load_script().prompts, start=1):  # the line each new or adopted still is from
        still, record = repo.shot_path(i), repo.shot_path(i).with_suffix(".prompt")
        if still.exists() and (still in stale or not record.exists()):
            record.write_text(_sha(line))
    shown = re.findall(r"^- shot (\d+):", report.read_text(), re.M) if report.exists() else []
    redo = sorted({int(s) for s in shown} | set(to_redo(repo.take_events()))) if report.exists() else None
    left = agent(redo or []) if agent and redo != [] else []
    video = repo.animated_video_path() if agent else repo.video_path()
    clips = [repo.clip_path(i) for i in range(1, n + 1)]
    if not fresh([video], stills_ + clips + [repo.voice_path(), root / "words.json", root / "animate.json"]):
        render()
    if not fresh([repo.thumbnail_path()], [root / "hook.txt", *stills_[:1]]):
        thumbnail()
    return left


def production_steps(make: Callable[[str], list[int]], queue: Path) -> dict[str, Step]:
    """`produce` always reaches produced, naming open shots. `review` makes the Short again (only open or labelled
    shots run) and queues it once every shot finished; an open shot is a failed run, so the attempts run out."""

    def produce_step(topic: str) -> str:
        return f"open shots {left}" if (left := make(topic)) else "every shot finished"

    def review_step(topic: str) -> str:
        if left := make(topic):
            raise RuntimeError(f"open shots {left}")
        return f"queued in {queue}"

    return {"produce": produce_step, "review": review_step}


def review_queue(store: MachineStore, short: Callable[[str], Path]) -> str:
    """Each Short awaiting the owner: its path, the notes of earlier rejects to check again, and the commands."""
    waiting = [r["topic"] for r in store.topics() if r["state"] == "awaiting_review" and not r["approved"]]
    rejects = [s for s in store.steps() if s["step"] == "reject"]
    rows = [
        f"- {t}: {short(t)}\n"
        + "".join(f"  - check again: {s['result']}\n" for s in rejects if s["topic"] == t)
        + f'  `just approve {t}` or `just reject {t} "0:23 what is wrong" -c <category>`'
        for t in waiting
    ]
    return "# Shorts awaiting review\n\n" + ("\n".join(rows) or "None.") + "\n"
