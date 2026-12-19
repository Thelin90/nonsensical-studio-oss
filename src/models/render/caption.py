from dataclasses import dataclass


@dataclass(frozen=True)
class Caption:
    """Burned-in caption text shown between start and end."""

    text: str
    start: float
    end: float
