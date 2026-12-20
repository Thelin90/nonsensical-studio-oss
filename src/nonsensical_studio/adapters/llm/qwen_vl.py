"""Qwen3-VL-8B (Apache 2.0, 4-bit MLX) as a local judge: same lesson-built prompts as the Claude judges, so
`just eval-gate` / `just judge-stills --labels` can compare the two on the owner's labels."""

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.claude_judge import CHECKLIST, SEVERE, contact_sheets
from nonsensical_studio.adapters.llm.trace import file_sha
from nonsensical_studio.domain.animation.takes import CATEGORIES
from nonsensical_studio.domain.llm.context import version
from nonsensical_studio.domain.stills.still_judge import STILL_CATEGORIES, verdict
from nonsensical_studio.models.animation.verdict import Verdict

VLM_PYTHON = Path.home() / "code" / "vlm" / ".venv" / "bin" / "python"
MODEL = "mlx-community/Qwen3-VL-8B-Instruct-4bit"
WORKER = Path(__file__).with_name("qwen_vl_worker.py")


def ask_qwen_json(prompt: str, images: list[Path], timeout: int = 900, kind: str = "") -> Any:
    from nonsensical_studio.adapters.llm.trace import traced

    return traced(kind, f"qwen:{MODEL}", prompt, images, lambda: _ask(prompt, images, timeout))


def _ask(prompt: str, images: list[Path], timeout: int) -> Any:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(prompt)
    cmd = ["nice", "-n", "10", str(VLM_PYTHON), str(WORKER), MODEL, f.name, *map(str, images)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=True).stdout
    text = json.loads(out.strip().splitlines()[-1])["text"]
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON in Qwen's answer: {text[:300]}")
    return loads_lenient(match.group(0))


def loads_lenient(raw: str) -> Any:
    """Qwen sometimes drops the comma between two fields (Stubby, 2026-12-14: the still-judge eval crashed on
    'Expecting , delimiter'). Add missing commas between a value and the next key, then parse."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return json.loads(re.sub(r'(["\d\]}]|true|false|null)\s*\n(\s*")', r"\1,\n\2", raw))


class QwenStillJudge:
    def __init__(self, template: str, rules: list[str], notes: str = "", reference: Path | None = None) -> None:
        self.template, self.rules, self.notes, self.reference = template, rules, notes, reference
        self.version = "QS-" + version(template, rules + [file_sha(reference)])

    def judge(self, still: Path, line: str, era: str) -> Verdict:
        prompt = self.template.format(
            still="(attached image 1)",
            reference="(attached image 2)" if self.reference else "-",
            line=line.replace('"', "'"),
            era=era or "-",
            rules=self.notes or "-",
            severity_rules="\n".join(self.rules),
            categories=json.dumps(list(STILL_CATEGORIES[1:])),
        )
        images = [still, self.reference] if self.reference else [still]
        return verdict(ask_qwen_json(prompt, images, kind="still_judge"))


class QwenClipJudge:
    """Same prompt as ClaudeJudge (prompts/judge.md + judge lessons), the two contact sheets attached as images."""

    def __init__(self, work: Path, notes: str = "", template: str = "", rules: list[str] | None = None) -> None:
        self.work, self.notes, self.template, self.rules = work, notes, template, rules or []
        self.version = "QL-" + version(template, self.rules)

    def judge(self, clip: Path, source: Path, checks: list[str]) -> Verdict:
        sheet, ends = contact_sheets(clip, source, self.work / f"{clip.parent.name}-{clip.stem}")
        prompt = self.template.format(
            sheet="(attached image 1)",
            ends="(attached image 2)",
            rules=self.notes or "-",
            checklist=CHECKLIST,
            checks="\n".join(f"- {c}" for c in checks) or "- (none)",
            exemplars="",
            severity_rules="\n".join(self.rules),
            categories=list(CATEGORIES[1:]),
        )
        answer = ask_qwen_json(prompt, [sheet, ends], kind="clip_judge")
        issues = [i for i in answer.get("issues", []) if i.get("category") in CATEGORIES]
        severe = [i for i in issues if int(i.get("severity", 3)) >= SEVERE]
        reasons = "; ".join(f"[{i.get('severity')}] {i['category']}: {i.get('what', '')}" for i in issues)
        return Verdict(not severe, sorted({i["category"] for i in severe}), reasons)
