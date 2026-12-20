from typing import Protocol

from nonsensical_studio.models.research.topic import ScoredTopic


class TopicBacklog(Protocol):
    """Ranked list of topics to make next, and the ones already made."""

    def save(self, ranked: list[ScoredTopic]) -> None: ...
    def used(self) -> set[str]: ...
    def mark_used(self, name: str) -> None: ...
