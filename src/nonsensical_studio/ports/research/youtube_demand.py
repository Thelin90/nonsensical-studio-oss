from collections.abc import Callable

from nonsensical_studio.models.research.demand import Demand

YoutubeDemand = Callable[[str], Demand]  # topic -> YouTube demand
