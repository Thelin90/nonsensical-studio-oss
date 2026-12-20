from dataclasses import dataclass, field


@dataclass(frozen=True)
class Verdict:
    """What the judge (a vision model looking at frames) concluded about one take."""

    passed: bool
    categories: list[str] = field(default_factory=list)  # from domain.animation.takes.CATEGORIES
    reasons: str = ""
