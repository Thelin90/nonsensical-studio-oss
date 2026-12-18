from typing import Protocol


class InterestSource(Protocol):
    """General public interest in a topic (e.g. Wikipedia page views)."""

    def interest(self, wikipedia_title: str) -> tuple[float, float]:
        """(average daily views over the last 30 days, last 30 days vs the 90 before)."""
        ...
