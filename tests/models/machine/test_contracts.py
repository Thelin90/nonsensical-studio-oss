import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked
from nonsensical_studio.models.machine.contracts import MachineStep, MachineTopic


def test_machine_rows() -> None:
    topic = {"topic": "a-topic", "state": "idea", "attempts": 0, "approved": False, "updated": "2026-01-01T09:00:00"}
    assert checked([topic], MachineTopic, "topics")
    step = {"id": 1, "topic": "a-topic", "step": "research", "start": "2026-01-01T09:00:00", "end": None,
            "result": None, "error": None}  # fmt: skip
    assert checked([step], MachineStep, "steps")
    with pytest.raises(ContractError, match="field state"):
        checked([topic | {"state": "lost"}], MachineTopic, "topics")
