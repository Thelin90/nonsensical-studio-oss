"""Data contracts for the rows machine.db exports: one per topic, one per step run."""

import pandera.polars as pa

from nonsensical_studio.domain.machine.states import STATES


class MachineTopic(pa.DataFrameModel):
    topic: str = pa.Field(unique=True, str_length={"min_value": 1})
    state: str = pa.Field(isin=list(STATES))
    attempts: int = pa.Field(ge=0)  # failed runs of the current step
    approved: bool
    updated: str


class MachineStep(pa.DataFrameModel):
    """One run of a step: append-only; a run with no end was stopped midway."""

    id: int = pa.Field(unique=True)
    topic: str
    step: str
    start: str
    end: str | None = pa.Field(nullable=True)
    result: str | None = pa.Field(nullable=True)
    error: str | None = pa.Field(nullable=True)
