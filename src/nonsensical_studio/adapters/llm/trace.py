"""The trace store: one span per model call (Claude or Qwen; era research, thinker, clip judge, still judge),
appended to logs/traces.jsonl with the full prompt, the images it looked at (by sha), the answer, the model and the
time taken. `just lake` loads it into brz_trace, so every eval can be replayed and judges compared on the same
inputs."""

import hashlib
import json
import re
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nonsensical_studio.config import LOGS

TRACES = LOGS / "traces.jsonl"
_IMAGE = re.compile(r"(/[^\s'\"()]+\.(?:png|jpg|jpeg|webp))")


def file_sha(path: Path | None) -> str:
    """Short sha1 of a file's bytes; '-' for no file (used in judge versions and trace spans)."""
    if path is None:
        return "-"
    return _sha(path)


def _sha(path: Path) -> str:
    try:
        return hashlib.sha1(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


def traced(kind: str, model: str, prompt: str, images: list[Path], call: Callable[[], Any],
           path: Path = TRACES) -> Any:  # fmt: skip
    """Run call() and record the span, whether it answers, fails or returns junk."""
    seen = images or [Path(p) for p in _IMAGE.findall(prompt)]
    span: dict[str, Any] = {
        "trace_id": uuid.uuid4().hex[:16],
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "kind": kind or "unlabelled",
        "model": model,
        "prompt_sha": hashlib.sha1(prompt.encode()).hexdigest()[:12],
        "prompt": prompt,
        "images": [{"path": str(p), "sha": _sha(p)} for p in seen],
    }
    start = time.perf_counter()
    try:
        answer = call()
        span |= {"ok": True, "answer": answer}
        return answer
    except Exception as e:
        span |= {"ok": False, "error": f"{type(e).__name__}: {str(e)[:500]}"}
        raise
    finally:
        span["seconds"] = round(time.perf_counter() - start, 2)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(span, default=str) + "\n")
