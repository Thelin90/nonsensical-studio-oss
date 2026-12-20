"""The topic backlog, stored as JSON in research/."""

import json
from dataclasses import asdict
from pathlib import Path

from nonsensical_studio.models.research.topic import ScoredTopic


class JsonBacklog:
    """research/topics.json (ranked, readable) and research/used.json (topics already made)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def save(self, ranked: list[ScoredTopic]) -> None:
        (self.root / "topics.json").write_text(json.dumps([asdict(s) for s in ranked], indent=1))

    def used(self) -> set[str]:
        path = self.root / "used.json"
        return set(json.loads(path.read_text())) if path.exists() else set()

    def mark_used(self, name: str) -> None:
        (self.root / "used.json").write_text(json.dumps(sorted(self.used() | {name}), indent=1))
