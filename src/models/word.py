from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    """One spoken word with its start and end time in seconds."""

    text: str
    start: float
    end: float
