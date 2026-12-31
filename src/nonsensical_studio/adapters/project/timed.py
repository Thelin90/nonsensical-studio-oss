"""Times every adapter call into logs/timings.jsonl."""

import json
import time
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.llm.trace import SECONDS
from nonsensical_studio.config import LOGS

TIMINGS = LOGS / "timings.jsonl"
SETTINGS = ("width", "height", "steps", "quantize", "exaggeration", "model_name")  # recorded when an adapter has them


def record(entry: dict[str, Any], path: Path = TIMINGS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


class Timed:
    """Wraps an adapter, object or function and logs how long each call takes."""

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
        start, ok, mark = time.perf_counter(), False, len(SECONDS)
        try:
            result = fn(*args, **kwargs)
            ok = True
            return result
        finally:
            settings = {k: getattr(self._inner, k) for k in SETTINGS if hasattr(self._inner, k)}
            seconds = round(time.perf_counter() - start, 2)
            SECONDS[mark:] = [seconds]  # spans traced inside this call are part of it
            entry = {
                "ts": time.time(),
                "model": self._model,
                "call": name,
                "seconds": seconds,
                "ok": ok,
                "tag": self._tag,
            }
            record(entry | settings, self._path)


def timed(inner: Any, model: str, tag: str = "") -> Any:
    return Timed(inner, model, tag=tag)
