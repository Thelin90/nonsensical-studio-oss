from typing import Protocol

from models.research.demand import Demand


class YoutubeDemand(Protocol):
    def demand(self, topic: str) -> Demand: ...
