"""Where a run's time and memory go, per kind of model call, from the trace spans (adapters/llm/trace.py)."""

from statistics import median
from typing import Any

COLUMNS = ("seconds", "load", "prompt_eval", "eval", "denoise", "swap_out_gb")


def summarise(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per kind: call count and the median of each column the spans have."""
    kinds: dict[str, list[dict[str, Any]]] = {}
    for s in spans:
        if s.get("ok"):
            kinds.setdefault(s.get("kind", "?"), []).append(s | s.get("stages", {}))
    rows = []
    for kind, group in sorted(kinds.items()):
        row: dict[str, Any] = {"kind": kind, "calls": len(group)}
        for col in COLUMNS:
            values = [float(g[col]) for g in group if isinstance(g.get(col), int | float)]
            row[col] = round(median(values), 2) if values else None
        rows.append(row)
    return rows


def table(rows: list[dict[str, Any]]) -> str:
    head = ("kind", "calls", *COLUMNS)
    lines = ["  ".join(f"{h:>12}" for h in head)]
    lines += ["  ".join(f"{'-' if r[h] is None else r[h]!s:>12}" for h in head) for r in rows]
    return "\n".join(lines)
