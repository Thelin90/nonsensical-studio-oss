from typing import Protocol

from nonsensical_studio.models.research.topic import Topic


class TopicIdeas(Protocol):
    """Proposes candidate topics (with angle, hook, title and fact checks), avoiding ones already made."""

    def propose(self, niche: str, count: int, avoid: list[str]) -> list[Topic]: ...
