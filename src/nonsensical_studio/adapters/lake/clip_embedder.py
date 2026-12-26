"""Talks to clip_embed_worker.py in the video-gen venv: a batch call for `just lake`, a long-lived text-only process
for the explorer's embed() SQL function."""

import json
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env

WORKER = Path(__file__).with_name("clip_embed_worker.py")


def _python() -> str:
    return str(VIDEO_GEN_DIR / ".venv" / "bin" / "python")


def embed_batch(items: list[dict[str, str]]) -> list[list[float]]:
    """[{"text": ...} | {"image": path}] -> vectors, in one worker run (low priority: never compete with Wan)."""
    if not items:
        return []
    feed = "".join(json.dumps(i) + "\n" for i in items)
    out = subprocess.run(
        ["nice", "-n", "19", _python(), str(WORKER)], input=feed, env=tool_env(), capture_output=True, text=True
    )
    if out.returncode != 0:
        raise RuntimeError(f"clip_embed_worker failed: {out.stderr[-500:]}")
    lines = [json.loads(line) for line in out.stdout.splitlines() if line.startswith('{"embedding"')]
    return [r["embedding"] for r in _checked(lines)]


def _checked(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from nonsensical_studio.domain.project.contract import checked
    from nonsensical_studio.models.lake.contracts import EmbeddingLine

    return checked(lines, EmbeddingLine, WORKER.name)


class TextEmbedder:
    """embed('text') for SQL: starts the worker on first use and keeps it (about 1.7 GB while it lives)."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen[str] | None = None
        self.lock = threading.Lock()
        self.cache: dict[str, list[float]] = {}
        self.errors = Path(tempfile.gettempdir()) / "clip-embed-serve.err"

    def _failed(self, what: str) -> RuntimeError:
        tail = self.errors.read_text()[-400:] if self.errors.exists() else ""
        self.proc = None
        return RuntimeError(
            f"CLIP text worker {what}: {tail.strip().splitlines()[-1] if tail.strip() else 'no output'}"
        )

    def __call__(self, text: str) -> list[float]:
        if text in self.cache:
            return self.cache[text]
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self.proc = subprocess.Popen(
                    ["nice", "-n", "10", _python(), str(WORKER), "--serve"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors.open("w"), text=True,
                    env=tool_env(),
                )  # fmt: skip
                assert self.proc.stdout is not None
                if '"ready"' not in self.proc.stdout.readline():
                    raise self._failed("did not start")
            assert self.proc.stdin is not None and self.proc.stdout is not None
            try:
                self.proc.stdin.write(json.dumps({"text": text}) + "\n")
                self.proc.stdin.flush()
                line = self.proc.stdout.readline()
            except BrokenPipeError:
                line = ""
            if not line.startswith('{"embedding"'):
                raise self._failed("failed")
            vec: list[float] = _checked([json.loads(line)])[0]["embedding"]
        self.cache[text] = vec
        return vec
