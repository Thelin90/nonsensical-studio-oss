"""Times every adapter call into logs/timings.jsonl."""

import json
import time
from pathlib import Path
from typing import Any

from nonsensical_studio.config import LOGS

TIMINGS = LOGS / "timings.jsonl"
SETTINGS = ("width", "height", "steps", "quantize", "exaggeration", "model_name")  # recorded when an adapter has them


def record(entry: dict[str, Any], path: Path = TIMINGS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


class Timed:
    """Wraps any adapter, object or function, and logs how long each call takes to logs/timings.jsonl (for the Jobs
    tab and benches)."""

    def __init__(self, inner: Any, model: str, path: Path = TIMINGS, tag: str = "") -> None:
        self._inner, self._model, self._path, self._tag = inner, model, path, tag

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if not callable(attr) or name.startswith("_"):
            return attr
        return lambda *args, **kwargs: self._call(attr, name, *args, **kwargs)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._call(self._inner, self._inner.__name__, *args, **kwargs)

    def _call(self, fn: Any, name: str, *args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        ok = False
        try:
            result = fn(*args, **kwargs)
            ok = True
            return result
        finally:
            settings = {k: getattr(self._inner, k) for k in SETTINGS if hasattr(self._inner, k)}
            record(
                {
                    "ts": time.time(),
                    "model": self._model,
                    "call": name,
                    "seconds": round(time.perf_counter() - start, 2),
                    "ok": ok,
                    "tag": self._tag,
                    **settings,
                },
                self._path,
            )


def timed(inner: Any, model: str, tag: str = "") -> Any:
    return Timed(inner, model, tag=tag)


def summarise(lines: list[str], last: int = 15) -> dict[str, Any]:
    """Recent calls, and the median seconds per (model, call, tag)."""
    rows = [json.loads(line) for line in lines if line.strip()]
    groups: dict[str, list[float]] = {}
    for r in rows:
        if r.get("ok", True):
            groups.setdefault(f"{r['model']} · {r['call']}" + (f" · {r['tag']}" if r.get("tag") else ""), []).append(
                r["seconds"]
            )
    medians = [
        {"name": k, "runs": len(v), "median": sorted(v)[len(v) // 2], "best": min(v)} for k, v in sorted(groups.items())
    ]
    return {"recent": rows[-last:][::-1], "medians": medians}
