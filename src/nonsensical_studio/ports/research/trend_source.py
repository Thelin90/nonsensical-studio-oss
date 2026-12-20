from typing import Protocol


class TrendSource(Protocol):
    """Search-interest momentum (e.g. Google Trends)."""

    def momentum(self, query: str) -> float:
        """Last 4 weeks of search interest vs the 8 weeks before (1.0 = flat, 2.0 = doubled)."""
        ...
