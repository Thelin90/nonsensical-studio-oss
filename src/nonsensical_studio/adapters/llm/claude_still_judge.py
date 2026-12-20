"""The still judge: Claude (headless `claude -p`, Read tool) looks at one still with its narration line and the
era dossier, and says what is historically or narratively wrong before we spend GPU hours animating it."""

import json
from pathlib import Path

from nonsensical_studio.adapters.llm.claude_cli import ask_claude_json
from nonsensical_studio.adapters.llm.trace import file_sha
from nonsensical_studio.domain.llm.context import version
from nonsensical_studio.domain.stills.still_judge import STILL_CATEGORIES, verdict
from nonsensical_studio.models.animation.verdict import Verdict


class ClaudeStillJudge:
    """prompts/still_judge.md + the severity rules of every active `still-judge` lesson; version = hash of both."""

    def __init__(self, template: str, rules: list[str], notes: str = "", reference: Path | None = None) -> None:
        self.template, self.rules, self.notes, self.reference = template, rules, notes, reference
        self.version = "S-" + version(template, rules + [file_sha(reference)])

    def prompt(self, still: Path, line: str, era: str) -> str:
        return self.template.format(
            still=still,
            reference=self.reference or "-",
            line=line.replace('"', "'"),
            era=era or "-",
            rules=self.notes or "-",
            severity_rules="\n".join(self.rules),
            categories=json.dumps(list(STILL_CATEGORIES[1:])),
        )

    def judge(self, still: Path, line: str, era: str) -> Verdict:
        return verdict(
            ask_claude_json(self.prompt(still, line, era), allowed_tools="Read", timeout=600, kind="still_judge")
        )
