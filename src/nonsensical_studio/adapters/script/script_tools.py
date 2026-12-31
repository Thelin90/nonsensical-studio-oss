"""The research agent's tools on one project folder: each writes its files, then sets the state from what it wrote,
so the rules (domain/agent/policy.py) see the files, not the model's claim."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from nonsensical_studio.adapters.project.contract_files import read_era
from nonsensical_studio.domain.agent.policy import ScriptState
from nonsensical_studio.domain.project.contract import checked_one
from nonsensical_studio.domain.script.era import script_lint, subject_problems
from nonsensical_studio.domain.script.packaging import counts, title
from nonsensical_studio.domain.script.sentences import split_sentences
from nonsensical_studio.models.stills.contracts import SubjectTraits
from nonsensical_studio.ports import ScriptWriter

Tool = Callable[[ScriptState, str], str]


def script_state(root: Path, topic: str, brief: str = "") -> ScriptState:
    """Resume from the files: a killed step keeps what it wrote."""
    written = (root / "narration.txt").exists() and bool((root / "narration.txt").read_text().strip())
    subject, packaged = (root / "refs" / "subject.yaml").exists(), (root / "upload.md").exists()
    return ScriptState(topic, brief, (root / "era.json").exists(), written, subject=subject, packaged=packaged)


def script_tools(root: Path, writer: ScriptWriter, build_dossier: Callable[[str], dict[str, Any]],
                 words_per_second: float,
                 gather: Callable[[str, bool | None], str] | None = None) -> dict[str, Tool]:  # fmt: skip
    """`gather(name, real)` fetches pictures of a real subject once its traits are written."""
    era = root / "era.json"

    def lines(name: str = "narration.txt") -> list[str]:
        text = (root / name).read_text()
        return split_sentences(text) if name == "narration.txt" else [x for x in text.splitlines() if x.strip()]

    def write(name: str, rows: list[str]) -> None:
        (root / name).write_text("\n".join(rows) + "\n")

    def build(st: ScriptState, _: str) -> str:
        era.write_text(json.dumps(dossier := build_dossier(st.topic), indent=1))
        st.dossier = True
        return f"dossier: {len(dossier.get('events') or [])} events, {len(dossier.get('characters') or [])} characters"

    def write_script(st: ScriptState, instruction: str) -> str:
        dossier = read_era(era)
        if st.lint:  # a rewrite sees the lint's own words and its last draft, the failing lines blanked out
            bad = {int(n): e for e in st.lint for n in re.findall(r"\bline (\d+)", e)}  # a shown line is copied
            draft = "\n".join(f"{n}. " + (f"(write a new line: {bad[n]})" if n in bad else t)
                              for n, t in enumerate(lines(), 1))  # fmt: skip
            instruction += f"\nThe lint found: {'; '.join(st.lint)}\nYour last draft (keep what passed):\n{draft}"
        answer = writer.script(dossier, st.brief, instruction)
        rows = answer["lines"]
        write("narration.txt", [r["text"] for r in rows])
        write("prompts.txt", [r["prompt"] for r in rows])
        write("hook.txt", [h.upper() for h in answer["hook"]])  # the title over the opening is in capitals
        era.write_text(json.dumps(dossier | {"lines": {str(n): r["events"] for n, r in enumerate(rows, 1)}}, indent=1))
        st.written, st.lint = True, None
        return f"wrote {len(rows)} lines"

    def lint_script(st: ScriptState, _: str) -> str:
        st.lint = script_lint(read_era(era), lines(), lines("prompts.txt"), words_per_second)
        return "; ".join(st.lint) or "passes"

    def write_subject(st: ScriptState, _: str) -> str:
        answer = writer.subject(read_era(era))
        if wrong := subject_problems(read_era(era), answer["subject"]):
            raise ValueError("; ".join(wrong))
        keys = ("must", "never", "avoid_in_motion", "real", "name")
        traits = checked_one({k: answer[k] for k in keys if k in answer}, SubjectTraits, "subject")
        (root / "refs").mkdir(exist_ok=True)
        (root / "refs" / "subject.yaml").write_text(yaml.safe_dump(traits, sort_keys=False))
        write("subject.txt", [answer["subject"]])
        st.subject = True
        pictures = f"; {gather(traits.get('name') or '', traits.get('real'))}" if gather else ""
        return f"{answer['subject']}: must {'; '.join(traits['must'])}{pictures}"

    def package(st: ScriptState, instruction: str) -> str:
        dossier = read_era(era)
        if st.history and "package(" in st.history[-1]:  # a retry sees why the last pack was refused
            instruction += "\nThe last pack was refused: " + st.history[-1].split(" -> ", 1)[-1]
        a = writer.package(dossier, lines(), instruction)
        facts = [str(e.get("fact", "")) for e in dossier.get("events") or []]
        a["description"] = re.sub(r"\s*\((?:e\d+[,; ]*)+\)", "", a["description"])  # code drops the event ids
        found = title(a["title"], dossier.get("myths") or []) + counts(a["description"], facts)
        if found:
            return "not written: " + "; ".join(found)
        options = "\n".join(f"- {t}" for t in a["options"])
        text = f"## Title\n{a['title']}\n\n## Description\n{a['description']}\n\n## Title options\n{options}"
        write("upload.md", [f"# {st.topic}: upload pack\n", text])
        st.packaged = True
        return f"title: {a['title']}"

    return {"build_dossier": build, "write_script": write_script, "lint_script": lint_script,
            "write_subject": write_subject, "package": package}  # fmt: skip
