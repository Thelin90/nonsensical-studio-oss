from dataclasses import dataclass, field


@dataclass(frozen=True)
class Script:
    """What a short says and shows: one picture prompt per narration sentence."""

    narration: str
    prompts: list[str]
    hook_lines: list[str] = field(default_factory=list)  # big title over the opening
