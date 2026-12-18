from dataclasses import dataclass


@dataclass(frozen=True)
class Hook:
    """Big title over the opening seconds, replacing captions until `until`."""

    lines: list[str]
    until: float
