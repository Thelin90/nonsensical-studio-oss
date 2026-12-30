"""The Mac's memory as the admission check sees it: free GB (memory_pressure) and pages swapped out (vm_stat)."""

import re
import subprocess
import time
from collections.abc import Callable

from nonsensical_studio.config import MODEL_MEMORY
from nonsensical_studio.domain.project.memory import fits, needed_gb

PAGE = 16384  # Apple silicon page size in bytes


def _out(*cmd: str) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout
    except FileNotFoundError:  # not macOS: no budget to read
        return ""


def total_gb() -> float:
    return int(_out("sysctl", "-n", "hw.memsize") or 0) / 1e9


def free_gb() -> float:
    match = re.search(r"free percentage: (\d+)%", _out("memory_pressure"))
    return total_gb() * int(match.group(1)) / 100 if match else total_gb()


def swapped_out_gb() -> float:
    """Pages swapped out since boot, in GB: the difference across a call is what that call cost in swap."""
    match = re.search(r"Swapouts:\s+(\d+)", _out("vm_stat"))
    return int(match.group(1)) * PAGE / 1e9 if match else 0.0


def admit(model: str, unload: Callable[[], None], wait_s: int = 600, poll_s: float = 5.0) -> str:
    """Wait until `model` fits, unloading the warm vision model first; after wait_s it starts anyway (logged)."""
    peak, total = MODEL_MEMORY[model], total_gb()
    if fits(free_gb(), peak, total):
        return "fits"
    unload()
    deadline = time.monotonic() + wait_s
    while not fits(free := free_gb(), peak, total):
        if time.monotonic() > deadline:
            return f"started with {free:.1f} GB free of {needed_gb(peak, total):.1f} needed"
        time.sleep(poll_s)
    return "fits after unloading the vision model"


def heavy(model: str) -> str:
    """Admit a heavy model: the vision model is unloaded only when the heavy one needs its room."""
    from nonsensical_studio.adapters.llm.llm import unload

    return admit(model, unload)
