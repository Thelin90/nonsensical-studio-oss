import pytest

from nonsensical_studio.domain.lake.budget import GB, OverBudget, check


def test_budget_stops_at_half_of_free_tier() -> None:
    assert check({"class_a": 10}, "class_a") == []
    assert check({"class_a": 400_001}, "class_a")  # warning past 40%
    with pytest.raises(OverBudget):
        check({"class_a": 500_000}, "class_a")
    with pytest.raises(OverBudget):
        check({"stored_bytes": 5 * GB}, "class_a", add_bytes=1)  # 5 GB is our cap, half of the free 10
