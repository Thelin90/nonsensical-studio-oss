"""The memory budget: a heavy model starts only when it fits, so the Mac never swaps a model in and out.

On a 24 GB Mac a Wan take that started beside other models swapped out 78 GB and spent 149 s a step."""

HEADROOM_GB = 3.0  # macOS and the agent itself
MAX_SHARE = 0.85  # a model larger than the machine still runs, with everything else unloaded first


def needed_gb(peak_gb: float, total_gb: float) -> float:
    """Free memory a model needs before it starts."""
    return min(peak_gb + HEADROOM_GB, total_gb * MAX_SHARE)


def fits(free_gb: float, peak_gb: float, total_gb: float) -> bool:
    return free_gb >= needed_gb(peak_gb, total_gb)
