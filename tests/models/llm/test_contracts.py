from typing import Any

import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked
from nonsensical_studio.models.llm.contracts import Lesson

LESSONS: list[dict[str, Any]] = [
    {"id": "judge-extra-limb", "rule": "Fail an extra leg.", "severity_rule": "An extra leg is severity 3.",
     "roles": ["judge"], "tags": []},
    {"id": "thinker-calm", "rule": "Keep a fragile subject calm.", "roles": ["thinker"], "tags": [],
     "status": "retired"},
]  # fmt: skip


def test_lessons_accept() -> None:
    assert checked(LESSONS, Lesson, "lessons.yaml") == LESSONS


@pytest.mark.parametrize(
    "broken, check",
    [
        ({"id": "Thinker Calm"}, "id"),
        ({"id": "judge-extra-limb"}, "id"),
        ({"roles": ["critic"]}, "roles"),
        ({"roles": ["judge"]}, "judges_read_severity_rule"),
        ({"status": "paused"}, "status"),
    ],
)
def test_lessons_reject_a_broken_row(broken: dict[str, Any], check: str) -> None:
    with pytest.raises(ContractError, match=check):
        checked([LESSONS[0], LESSONS[1] | broken], Lesson, "lessons.yaml")
