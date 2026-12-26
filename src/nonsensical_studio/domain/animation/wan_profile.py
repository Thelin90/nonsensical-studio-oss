"""Median seconds per phase and step, and swap, per Wan setting, from the per-take profiles."""

from statistics import median
from typing import Any

PHASES = (
    "load",
    "text_encode",
    "load_experts",
    "load_expert_2",
    "to_device",
    "decode",
    "export",
    "upscale_interpolate",
)
MEMORY = ("swap_peak_gb", "swapped_out_gb", "gpu_peak_gb", "mps_peak_gb")  # mps_peak_gb: older takes


def _median(values: list[float]) -> float | None:
    return round(median(values), 1) if values else None


def summarise(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per tag: takes, failed, median of each phase, of the per-take median step, of the total, of memory."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(str(r.get("tag", "?")), []).append(r)
    out = []
    for tag, takes in sorted(groups.items()):
        ok = [t for t in takes if t.get("ok", True)]
        row: dict[str, Any] = {"tag": tag, "takes": len(ok), "failed": len(takes) - len(ok)}
        for p in PHASES:
            row[p] = _median([t["phases"][p] for t in ok if p in t.get("phases", {})])
        row["step"] = _median([median(t["steps"]) for t in ok if t.get("steps")])
        row["steps"] = _median([len(t["steps"]) for t in ok if t.get("steps")])
        totals = [sum(t.get("phases", {}).values()) + sum(t.get("steps", [])) for t in ok if t.get("steps")]
        row["total"] = _median(totals)
        for m in MEMORY:
            row[m] = _median([t["memory"][m] for t in takes if t.get("memory", {}).get(m) is not None])
        out.append(row)
    return out


def table(summary: list[dict[str, Any]]) -> str:
    """A text table of the columns any row has; empty cells as '-'."""
    columns = ["tag", "takes", "failed", "steps", "step", *PHASES, "total", *MEMORY]
    columns = [c for c in columns if any(r.get(c) is not None for r in summary)]
    cells = [[c] + ["-" if r.get(c) is None else str(r[c]) for r in summary] for c in columns]
    widths = [max(len(x) for x in col) for col in cells]
    lines = ["  ".join(col[i].ljust(w) for col, w in zip(cells, widths, strict=True)) for i in range(len(summary) + 1)]
    return "\n".join(lines[:1] + ["  ".join("-" * w for w in widths)] + lines[1:])
