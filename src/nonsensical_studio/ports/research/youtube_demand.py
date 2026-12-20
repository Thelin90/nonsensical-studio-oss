from typing import Protocol

from nonsensical_studio.models.research.demand import Demand


class YoutubeDemand(Protocol):
    def demand(self, topic: str) -> Demand: ...
