"""The trace store: one span per model call in logs/traces.jsonl (prompt, images by sha, answer, model, seconds);
`just lake` loads it into brz_trace, so every eval can be replayed."""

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
    """Short sha1 of a file's bytes; '-' for no file, '' for an unreadable one."""
    if path is None:
        return "-"
    try:
        return hashlib.sha1(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


STEP: list[str] = []  # trace ids since the agent's last step; the runner takes them with step_traces()
SECONDS: list[float] = []  # model seconds since the agent's last step: traced spans and timed adapter calls


def step_traces() -> list[str]:
    taken = STEP[:]
    STEP.clear()
    return taken


def step_minutes() -> float | None:
    """GPU minutes of the agent's last step, from its model calls; None when it made none."""
    taken = round(sum(SECONDS) / 60, 3) if SECONDS else None
    SECONDS.clear()
    return taken


def traced(kind: str, model: str, prompt: str, images: list[Path], call: Callable[[], Any],
           path: Path = TRACES) -> Any:  # fmt: skip
    """Run call() and record the span, whether it answers, fails or returns junk."""
    seen = images or [Path(p) for p in _IMAGE.findall(prompt)]
    span: dict[str, Any] = {"trace_id": uuid.uuid4().hex[:16], "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "kind": kind or "unlabelled", "model": model,
                            "prompt_sha": hashlib.sha1(prompt.encode()).hexdigest()[:12], "prompt": prompt,
                            "images": [{"path": str(p), "sha": file_sha(p)} for p in seen]}  # fmt: skip
    from nonsensical_studio.adapters.project.memory import swapped_out_gb

    STEP.append(span["trace_id"])
    start, swap = time.perf_counter(), swapped_out_gb()
    try:
        answer = call()
        span |= {"ok": True, "answer": answer}
        return answer
    except Exception as e:
        span |= {"ok": False, "error": f"{type(e).__name__}: {str(e)[:500]}"}
        raise
    finally:
        from nonsensical_studio.adapters.llm.llm import TIMING

        span["seconds"] = round(time.perf_counter() - start, 2)
        SECONDS.append(span["seconds"])
        span["swap_out_gb"] = round(swapped_out_gb() - swap, 2)  # what this call cost in swap
        span |= {"stages": dict(TIMING)} if span.get("ok") and TIMING else {}
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(span, default=str) + "\n")
