"""Check rows of a file against its data contract: a Pandera model over a Polars frame (models/<stage>/contracts.py).

Rows are plain dicts, as read from JSON or YAML. Each declared column becomes a typed Polars series; extra keys pass,
so newer writers stay readable. A {name: number} map is stored as a list of {"key", "value"} structs.
"""

from typing import Any, Optional

import pandera.polars as pa
import polars as pl

Row = dict[str, Any]
TEXTS = pl.List(pl.String)
NUMBERS = pl.List(pl.Struct({"key": pl.String, "value": pl.Float64}))  # a {name: number} map


def maybe(dtype: pl.DataType) -> Any:
    """An optional column of a Polars type, which has no `X | None` form."""
    return Optional[dtype]  # noqa: UP007, UP045


class ContractError(ValueError):
    """A row breaks its contract: the message names the file, the row (from 1) and the field."""


def _is_map(dtype: pl.DataType) -> bool:
    inner = getattr(dtype, "inner", None)
    names = [f.name for f in inner.fields] if isinstance(inner, pl.Struct) else []
    return isinstance(dtype, pl.List) and names == ["key", "value"]


def _instance(kind: Any) -> pl.DataType:
    dtype: pl.DataType = kind() if isinstance(kind, type) else kind
    return dtype


def _cell(value: Any, dtype: pl.DataType) -> Any:
    """A JSON value in the shape of its Polars type; bools never pass as numbers, nor text as a list."""
    if isinstance(value, bool) and (dtype.is_integer() or dtype.is_float()):
        raise TypeError("a bool is not a number")
    if isinstance(dtype, pl.List) and value is not None and not isinstance(value, list | dict):
        raise TypeError("expected a list")
    if isinstance(dtype, pl.Struct) and value is not None and not isinstance(value, dict):
        raise TypeError("expected an object")
    if _is_map(dtype) and isinstance(value, dict):
        return [{"key": k, "value": v} for k, v in value.items()]
    if isinstance(dtype, pl.Struct) and isinstance(value, dict):
        return {f.name: _cell(value.get(f.name), _instance(f.dtype)) for f in dtype.fields}
    return value


def _series(name: str, values: list[Any], kind: pl.DataType | type[pl.DataType], where: str) -> pl.Series:
    dtype = _instance(kind)
    for i, value in enumerate(values, start=1):
        try:
            pl.Series(name, [_cell(value, dtype)], dtype=dtype, strict=True)
        except (TypeError, ValueError, pl.exceptions.PolarsError):
            raise ContractError(f"{where} row {i} field {name}: expected {dtype}, got {value!r:.80}") from None
    return pl.Series(name, [_cell(v, dtype) for v in values], dtype=dtype, strict=True)


def checked(rows: list[Row], model: type[pa.DataFrameModel], where: str) -> list[Row]:
    """The rows, unchanged, once every one meets the contract; else ContractError for the first bad row."""
    if not rows:
        return rows
    bad = [i for i, r in enumerate(rows, start=1) if not isinstance(r, dict)]
    if bad:
        raise ContractError(f"{where} row {bad[0]}: expected an object")
    columns = model.to_schema().columns
    frame = pl.DataFrame([_series(n, [r.get(n) for r in rows], c.dtype.type, where) for n, c in columns.items()])
    try:
        model.validate(frame, lazy=True)
    except pa.errors.SchemaErrors as e:
        first = e.failure_cases.sort("index", nulls_last=True).row(0, named=True)
        row = "" if first["index"] is None else f" row {first['index'] + 1}"
        reason = f"{first['check']} (got {first['failure_case']})"
        raise ContractError(f"{where}{row} field {first['column']}: {reason}") from None
    return rows


def checked_one(row: Row, model: type[pa.DataFrameModel], where: str) -> Row:
    """One object (a JSON file or a worker's JSON line) against its contract."""
    if not isinstance(row, dict):
        raise ContractError(f"{where}: expected an object")
    return checked([row], model, where)[0]
