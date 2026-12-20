"""Qwen3-VL (Apache 2.0) as a judge: same lesson-built prompts as the Claude judges, so `just eval-gate` /
`just judge-stills --labels` can compare the two on the owner's labels.

Two backends:
- default: Qwen3-VL-8B 4-bit on Apple silicon (MLX worker script);
- `QWEN_ENDPOINT` set: any OpenAI-compatible server (e.g. `vllm serve Qwen/Qwen3-VL-30B-A3B-Instruct`), with
  `QWEN_MODEL` and an optional `QWEN_API_KEY`. The answer is forced to match the judge's JSON Schema there.
"""

import base64
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.claude_judge import CHECKLIST, SEVERE, contact_sheets
from nonsensical_studio.adapters.llm.trace import file_sha
from nonsensical_studio.domain.animation.takes import CATEGORIES
from nonsensical_studio.domain.llm.context import version
from nonsensical_studio.domain.llm.judge_schema import issues_schema
from nonsensical_studio.domain.stills.still_judge import STILL_CATEGORIES, verdict
from nonsensical_studio.models.animation.verdict import Verdict

VLM_PYTHON = Path.home() / "code" / "vlm" / ".venv" / "bin" / "python"
MODEL = "mlx-community/Qwen3-VL-8B-Instruct-4bit"
WORKER = Path(__file__).with_name("qwen_vl_worker.py")


def endpoint_model() -> str:
    """The served model when QWEN_ENDPOINT is set, else "" (the local MLX model)."""
    return os.environ.get("QWEN_MODEL", "Qwen/Qwen3-VL-30B-A3B-Instruct") if os.environ.get("QWEN_ENDPOINT") else ""


def ask_qwen_json(
    prompt: str, images: list[Path], timeout: int = 900, kind: str = "", schema: dict[str, Any] | None = None
) -> Any:
    from nonsensical_studio.adapters.llm.trace import traced

    if os.environ.get("QWEN_ENDPOINT"):
        model = endpoint_model()
        return traced(kind, f"qwen:{model}", prompt, images, lambda: _ask_endpoint(prompt, images, timeout, schema))
    return traced(kind, f"qwen:{MODEL}", prompt, images, lambda: _ask(prompt, images, timeout))


def chat_payload(model: str, prompt: str, images: list[bytes], schema: dict[str, Any] | None) -> dict[str, Any]:
    """An OpenAI-style chat request: the images first, then the prompt; a schema forces the JSON shape."""
    content: list[dict[str, Any]] = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode()}}
        for b in images
    ]
    content.append({"type": "text", "text": prompt})
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": 3000,
    }
    if schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "judge", "schema": schema, "strict": True},
        }
    return payload


def _ask_endpoint(prompt: str, images: list[Path], timeout: int, schema: dict[str, Any] | None) -> Any:
    payload = chat_payload(endpoint_model(), prompt, [p.read_bytes() for p in images], schema)
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("QWEN_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    url = os.environ["QWEN_ENDPOINT"].rstrip("/") + "/v1/chat/completions"
    req = urllib.request.Request(url, json.dumps(payload).encode(), headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = json.load(r)["choices"][0]["message"]["content"]
    return loads_lenient(text)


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


def _model_tag() -> list[str]:
    """Served-model verdicts get their own version, so cached answers of another model are never reused."""
    model = endpoint_model()
    return [model] if model else []


class QwenStillJudge:
    def __init__(self, template: str, rules: list[str], notes: str = "", reference: Path | None = None) -> None:
        self.template, self.rules, self.notes, self.reference = template, rules, notes, reference
        self.version = "QS-" + version(template, rules + [file_sha(reference)] + _model_tag())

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
        schema = issues_schema(list(STILL_CATEGORIES[1:]))
        return verdict(ask_qwen_json(prompt, images, kind="still_judge", schema=schema))


class QwenClipJudge:
    """Same prompt as ClaudeJudge (prompts/judge.md + judge lessons), the two contact sheets attached as images."""

    def __init__(self, work: Path, notes: str = "", template: str = "", rules: list[str] | None = None) -> None:
        self.work, self.notes, self.template, self.rules = work, notes, template, rules or []
        self.version = "QL-" + version(template, self.rules + _model_tag())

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
        schema = issues_schema(list(CATEGORIES[1:]))
        answer = ask_qwen_json(prompt, [sheet, ends], kind="clip_judge", schema=schema)
        issues = [i for i in answer.get("issues", []) if i.get("category") in CATEGORIES]
        severe = [i for i in issues if int(i.get("severity", 3)) >= SEVERE]
        reasons = "; ".join(f"[{i.get('severity')}] {i['category']}: {i.get('what', '')}" for i in issues)
        return Verdict(not severe, sorted({i["category"] for i in severe}), reasons)
