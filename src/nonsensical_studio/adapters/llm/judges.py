"""The judges: an open vision model looks at a still (before animation) or at frames of a take (after), and says
what is wrong with it, as {"issues": [{"category", "severity": 1-3, "what"}]} forced by a JSON Schema.

Each prompt is a template (prompts/still_judge.md, prompts/judge.md) filled with the severity rule of every active
lesson for that judge in knowledge/lessons.yaml, so everything learned on every run reaches the judge. A judge's
version hashes template, rules and model: a new lesson or model re-judges cached takes instead of reusing verdicts.
"""

import json
import subprocess
from pathlib import Path

from nonsensical_studio.adapters.llm.llm import ask_json, model
from nonsensical_studio.adapters.llm.trace import file_sha
from nonsensical_studio.domain.animation.takes import CATEGORIES
from nonsensical_studio.domain.llm.context import version
from nonsensical_studio.domain.llm.judge_schema import SHORT_WHAT, issues_schema
from nonsensical_studio.domain.stills.still_judge import STILL_CATEGORIES, verdict
from nonsensical_studio.models.animation.verdict import Verdict

CHECKLIST = """\
1. head_regrowth: does a body part the notes say is missing appear again (any part of it, or its outline)?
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


STILL_ANSWER_TOKENS = 800  # a full compact answer (one issue per category) fits in about 500
SEVERE = 3  # fail only what a casual viewer would notice; calibrated on the labelled takes (just eval-gate)


class StillJudge:
    """prompts/still_judge.md + the severity rules of every active `still-judge` lesson, with the owner-approved
    reference picture of the subject attached when there is one."""

    def __init__(self, template: str, rules: list[str], notes: str = "", reference: Path | None = None) -> None:
        self.template, self.rules, self.notes, self.reference = template, rules, notes, reference
        self.version = "S-" + version(template, rules + [notes, file_sha(reference), model()])

    def prompt(self, line: str, era: str) -> str:
        return self.template.format(
            still="(attached image 1)",
            reference="(attached image 2)" if self.reference else "-",
            line=line.replace('"', "'"),
            era=era or "-",
            rules=self.notes or "-",
            severity_rules="\n".join(self.rules),
            categories=json.dumps(list(STILL_CATEGORIES[1:])),
        )

    def judge(self, still: Path, line: str, era: str) -> Verdict:
        images = [still, self.reference] if self.reference else [still]
        categories = list(STILL_CATEGORIES[1:])
        schema = issues_schema(categories, max_issues=len(categories), max_what=SHORT_WHAT)
        answer = ask_json(
            self.prompt(line, era), images, kind="still_judge", schema=schema, answer_tokens=STILL_ANSWER_TOKENS
        )
        return verdict(answer)


class ClipJudge:
    """prompts/judge.md + every active `judge` lesson; the two contact sheets are attached as images."""

    def __init__(self, work: Path, notes: str = "", template: str = "", rules: list[str] | None = None) -> None:
        self.work = work  # where contact sheets are written (build/judge/)
        self.notes = notes  # project rules, e.g. "The subject is missing its head: any head is a defect"
        self.template, self.rules = template, rules or []
        self.version = "L-" + version(template, self.rules + [notes, model()])

    def prompt(self, checks: list[str]) -> str:
        return self.template.format(
            sheet="(attached image 1)",
            ends="(attached image 2)",
            rules=self.notes or "-",
            checklist=CHECKLIST,
            checks="\n".join(f"- {c}" for c in checks) or "- (none)",
            exemplars="",
            severity_rules="\n".join(self.rules),
            categories=list(CATEGORIES[1:]),
        )

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict:
        sheet, ends = contact_sheets(clip, source, self.work / f"{clip.parent.name}-{clip.stem}")
        answer = ask_json(
            self.prompt(checks), [sheet, ends], kind="clip_judge", schema=issues_schema(list(CATEGORIES[1:]))
        )
        issues = [i for i in answer.get("issues", []) if i.get("category") in CATEGORIES]
        severe = [i for i in issues if int(i.get("severity", 3)) >= SEVERE]
        reasons = "; ".join(f"[{i.get('severity')}] {i['category']}: {i.get('what', '')}" for i in issues)
        return Verdict(not severe, sorted({i["category"] for i in severe}), reasons)


def judge_notes(project: Path) -> str:
    path = project / "judge.txt"
    return path.read_text().strip() if path.exists() else ""


def ask_traits(image: Path, questions: dict[str, str]) -> dict[str, bool]:
    """Yes/no answers about the main animal in one picture (domain/stills/subject.trait_questions)."""
    prompt = "Look only at the main animal in the picture. Answer each question with true or false.\n" + "\n".join(
        f"{key}: {q}" for key, q in questions.items()
    )
    schema = {"type": "object", "properties": {k: {"type": "boolean"} for k in questions}, "required": list(questions)}
    answer: dict[str, bool] = ask_json(prompt, [image], kind="traits", schema=schema)
    return answer


def ask_same(still: Path, anchors: list[Path]) -> str:
    """Empty when the main animal of `still` is the individual in the anchor pictures, else the parts that differ.
    Trait questions passed an animal with other markings and leg colours: each trait was loosely true."""
    prompt = (
        f"Pictures 2 to {len(anchors) + 1} show one animal, the main character of this story. Compare the main animal "
        "in Picture 1 with it part by part: coat colours and their pattern, the colour of each leg down to the paws, "
        "face and head markings, ears, tail, build and size. Style and pose may differ. same: true only if it is "
        "that individual. differs: the parts that do not match."
    )
    props = {"same": {"type": "boolean"}, "differs": {"type": "string"}}
    schema = {"type": "object", "properties": props, "required": list(props)}
    answer = ask_json(prompt, [still, *anchors], kind="same_subject", schema=schema)
    return "" if answer.get("same") else str(answer.get("differs") or "another individual")


def ask_shows(image: Path, rules: list[str]) -> list[str]:
    """The never-show rules a picture breaks, one yes/no each: one long judge prompt passed a uniform its rules name."""
    if not rules:
        return []
    prompt = "Look at the whole picture, people and their clothes included. Answer true only if the picture shows it.\n"
    prompt += "\n".join(f"r{i}: Does the picture show {r.rstrip('.')}?" for i, r in enumerate(rules))
    keys = [f"r{i}" for i in range(len(rules))]
    schema = {"type": "object", "properties": {k: {"type": "boolean"} for k in keys}, "required": keys}
    answer = ask_json(prompt, [image], kind="never_show", schema=schema)
    return [r for k, r in zip(keys, rules, strict=True) if answer.get(k) is True]
