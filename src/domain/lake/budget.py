"""Never leave the R2 free tier (docs/data-lake.md, "Staying free").

Cloudflare has no spend cap, so the stop lives here: every remote operation is counted per calendar month in a
local ledger, and a call that would cross HALF of a free limit is refused before it is sent. Half, so that even a
miscount (or a run on a second machine) still lands inside the free tier.
"""

from dataclasses import dataclass

GB = 1024**3


@dataclass(frozen=True)
class FreeTier:
    storage_bytes: int = 10 * GB  # GB-month
    class_a: int = 1_000_000  # writes and lists per month
    class_b: int = 10_000_000  # reads per month


FREE = FreeTier()
SHARE = 0.5  # we stop at half of every free limit
WARN_SHARE = 0.4


class OverBudget(RuntimeError):
    """Raised before an operation that would take us past our share of the free tier."""


def check(used: dict[str, int], op: str, count: int = 1, add_bytes: int = 0, tier: FreeTier = FREE) -> list[str]:
    """Raise OverBudget if this operation would cross SHARE of a free limit; else return warnings (maybe empty).

    used: this month's counts {"class_a", "class_b"} plus "stored_bytes" (current bucket size).
    op: "class_a" (PUT, LIST, multipart) or "class_b" (GET, HEAD). Deletes are free and are not checked.
    """
    limits = {"class_a": tier.class_a, "class_b": tier.class_b, "stored_bytes": tier.storage_bytes}
    after = {**used, op: used.get(op, 0) + count, "stored_bytes": used.get("stored_bytes", 0) + add_bytes}
    warnings = []
    for key, limit in limits.items():
        if after.get(key, 0) > SHARE * limit:
            raise OverBudget(f"{key} would reach {after[key]:,} of {limit:,} free ({SHARE:.0%} cap): stopped")
        if after.get(key, 0) > WARN_SHARE * limit:
            warnings.append(f"{key} at {after[key]:,} of {limit:,} free")
    return warnings
