import pandera.polars as pa
import polars as pl
import pytest

from nonsensical_studio.domain.project.contract import TEXTS, ContractError, checked, checked_one, maybe

SIZES = pl.List(pl.Struct({"key": pl.String, "value": pl.Float64}))


class Point(pa.DataFrameModel):
    name: str
    x: float = pa.Field(ge=0)
    tags: maybe(TEXTS) = pa.Field(nullable=True)  # type: ignore[valid-type]
    sizes: maybe(SIZES) = pa.Field(nullable=True)  # type: ignore[valid-type]


def test_good_rows_come_back_unchanged() -> None:
    rows = [{"name": "a", "x": 1, "tags": ["t"], "sizes": {"w": 2.5}, "extra": True}, {"name": "b", "x": 0.5}]
    assert checked(rows, Point, "points.jsonl") == rows
    assert checked([], Point, "points.jsonl") == []


def test_a_failed_check_names_file_row_and_field() -> None:
    with pytest.raises(ContractError, match=r"points.jsonl row 2 field x: greater_than_or_equal_to"):
        checked([{"name": "a", "x": 1}, {"name": "b", "x": -1}], Point, "points.jsonl")


def test_a_wrong_type_names_file_row_and_field() -> None:
    with pytest.raises(ContractError, match=r"points.jsonl row 1 field x: expected Float64"):
        checked([{"name": "a", "x": "far"}], Point, "points.jsonl")
    with pytest.raises(ContractError, match="field x"):
        checked([{"name": "a", "x": True}], Point, "points.jsonl")
    with pytest.raises(ContractError, match="field sizes"):
        checked([{"name": "a", "x": 1, "sizes": {"w": "wide"}}], Point, "points.jsonl")


def test_a_missing_required_field_fails() -> None:
    with pytest.raises(ContractError, match="row 1 field name"):
        checked([{"x": 1}], Point, "points.jsonl")


def test_one_object() -> None:
    assert checked_one({"name": "a", "x": 1}, Point, "worker")["x"] == 1
    with pytest.raises(ContractError, match="worker: expected an object"):
        checked_one([1], Point, "worker")  # type: ignore[arg-type]
