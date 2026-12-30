"""Runs a worker script in the video-gen venv and reads its last JSON line."""

import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env

if TYPE_CHECKING:
    import pandera.polars as pa

VIDEO_GEN_PY = VIDEO_GEN_DIR / ".venv" / "bin" / "python"


def run_worker(
    worker: Path, args: list[str], failed: str, model: "type[pa.DataFrameModel] | None" = None, nice: bool = False
) -> dict[str, Any]:
    """The worker's last JSON line, checked against `model`; RuntimeError(failed: stderr) when it fails."""
    cmd = [*(["nice", "-n", "19"] if nice else []), str(VIDEO_GEN_PY), str(worker), *args]
    result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True)
    lines = [line for line in result.stdout.splitlines() if line.startswith("{")]
    if result.returncode != 0 or not lines:
        raise RuntimeError(f"{failed}: {result.stderr[-800:]}")
    from nonsensical_studio.domain.project.contract import checked_one

    row = json.loads(lines[-1])
    return checked_one(row, model, worker.name) if model else row


def make(cmd: list[str], out: Path, model: str, failed: str) -> str:
    """Run a heavy model's command once it fits in memory; its stderr, or RuntimeError when `out` is missing."""
    from nonsensical_studio.adapters.project.memory import heavy

    heavy(model)
    result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True)
    if result.returncode != 0 or not out.exists():
        raise RuntimeError(f"{failed}: {result.stderr[-800:]}")
    return result.stderr
