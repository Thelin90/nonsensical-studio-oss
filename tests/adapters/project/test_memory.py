import pytest

from nonsensical_studio.adapters.project import memory


def test_admit_unloads_the_vision_model_and_waits_until_the_model_fits(monkeypatch: pytest.MonkeyPatch) -> None:
    free = iter([5.0, 5.0, 12.0, 20.0])
    monkeypatch.setattr(memory, "total_gb", lambda: 24.0)
    monkeypatch.setattr(memory, "free_gb", lambda: next(free))
    unloaded: list[bool] = []
    result = memory.admit("flux", lambda: unloaded.append(True), wait_s=60, poll_s=0)
    assert unloaded == [True] and result == "fits after unloading the vision model"


def test_admit_starts_anyway_after_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memory, "total_gb", lambda: 24.0)
    monkeypatch.setattr(memory, "free_gb", lambda: 2.0)
    assert memory.admit("flux", lambda: None, wait_s=0, poll_s=0).startswith("started with 2.0 GB free")
