"""The judge: Claude (headless `claude -p`) looks at frames of a take and says what is wrong with it.

Catches what the metric gate cannot measure (review 2026-12-09): a tiny beak growing behind the neck, a body
swelling upward, an arm vanishing in a crowd, an eyedropper that never reaches its target.
"""

import subprocess
from pathlib import Path

from nonsensical_studio.adapters.llm.claude_cli import ask_claude_json
from nonsensical_studio.domain.animation.takes import CATEGORIES
from nonsensical_studio.domain.llm.context import version
from nonsensical_studio.models.animation.verdict import Verdict

CHECKLIST = """\
1. head_regrowth: is there any head, beak, comb, wattle or eye on a subject that must be headless?
2. shape_change: compare FIRST and LAST: did the subject's body swell, stretch, grow taller, shrink or sink?
3. limb_loss: does any person or animal lose, gain or melt a limb, hand or face (look at people near the camera)?
4. intruder: do hands, people, objects or text appear that are not in the still?
5. frozen: does nothing meaningful move between frames (only noise)?
6. steam / blur / chaos: steam or smoke from the subject, smeared regions, or melting chaos?
7. unnatural_hands: do any person's hands or arms move in a way a real person cannot (look at every person)?"""


def _frames(clip: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
         "stream=nb_read_packets", "-of", "csv=p=0", str(clip)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    return int(out.strip())


def contact_sheets(clip: Path, source: Path, folder: Path) -> tuple[Path, Path]:
    """sheet.png: the still then 6 evenly spaced frames; ends.png: first and last frame side by side, larger."""
    folder.mkdir(parents=True, exist_ok=True)
    n = _frames(clip)
    picks = [round(i * (n - 1) / 5) for i in range(6)]
    select = "+".join(f"eq(n\\,{i})" for i in picks)
    sheet, ends = folder / "sheet.png", folder / "ends.png"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(source), "-i", str(clip), "-filter_complex",
         f"[0]scale=270:480[s];[1]select='{select}',scale=270:480,tile=6x1[t];[s][t]hstack", "-frames:v", "1",
         str(sheet)],
        check=True,
    )  # fmt: skip
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(clip), "-filter_complex",
         f"[0]select='eq(n\\,0)+eq(n\\,{n - 1})',scale=540:960,tile=2x1", "-frames:v", "1", str(ends)],
        check=True,
    )  # fmt: skip
    return sheet, ends


SEVERE = 3  # fail only what a casual viewer would notice; calibrated on the labelled takes (just eval-gate)


class ClaudeJudge:
    """The prompt is prompts/judge.md filled with every active judge lesson in knowledge/lessons.yaml: everything
    learned on every run reaches the judge. The version is a hash of template + rules, so a new lesson changes it
    and `just eval-gate` re-judges the labelled takes instead of reusing old verdicts."""

    def __init__(self, work: Path, notes: str = "", template: str = "", rules: list[str] | None = None) -> None:
        self.work = work  # where contact sheets are written (build/judge/)
        self.notes = notes  # project rules, e.g. "Mike is HEADLESS: any head or beak is a defect"
        self.template, self.rules = template, rules or []
        self.version = "L-" + version(template, self.rules)

    def prompt(self, sheet: Path, ends: Path, checks: list[str]) -> str:
        return self.template.format(
            sheet=sheet,
            ends=ends,
            rules=self.notes or "-",
            checklist=CHECKLIST,
            checks="\n".join(f"- {c}" for c in checks) or "- (none)",
            exemplars="",
            severity_rules="\n".join(self.rules),
            categories=list(CATEGORIES[1:]),
        )

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict:
        sheet, ends = contact_sheets(clip, source, self.work / f"{clip.parent.name}-{clip.stem}")
        answer = ask_claude_json(self.prompt(sheet, ends, checks), allowed_tools="Read", timeout=600, kind="clip_judge")
        issues = [i for i in answer.get("issues", []) if i.get("category") in CATEGORIES]
        severe = [i for i in issues if int(i.get("severity", 3)) >= SEVERE]
        reasons = "; ".join(f"[{i['severity']}] {i['category']}: {i.get('what', '')}" for i in issues)
        return Verdict(not severe, sorted({i["category"] for i in severe}), reasons)


def judge_notes(project: Path) -> str:
    path = project / "judge.txt"
    return path.read_text().strip() if path.exists() else ""
