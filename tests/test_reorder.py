import pytest

from domain.shots import reorder_map


def test_reorder_puts_the_payoff_first_and_drops_a_shot() -> None:
    m = reorder_map([3, 1, 2, 5, 6, 7, 8, 9, 10], 10)
    assert m[1] == 3 and m[2] == 1 and m[4] == 5 and m[9] == 10 and len(m) == 9


def test_reorder_rejects_repeats_and_unknown_shots() -> None:
    with pytest.raises(ValueError):
        reorder_map([1, 1], 10)
    with pytest.raises(ValueError):
        reorder_map([11], 10)
