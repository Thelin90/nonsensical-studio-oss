"""Data contracts for the rows machine.db exports: one per topic, one per step run, one per agent step."""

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


class TrajectoryStep(pa.DataFrameModel):
    """One agent step in one run: what it saw (the still's sha), did, got, and the model calls it made."""

    run_id: str
    topic: str
    shot: int = pa.Field(ge=1)
    n: int = pa.Field(ge=1)
    tool: str
    result: str
    still_sha: str
    engine: str
