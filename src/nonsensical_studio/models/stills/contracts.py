"""Data contracts for stills files: the recurring subject's traits (refs/subject.yaml) and still_identity_worker.py."""

import pandera.polars as pa
import polars as pl

from nonsensical_studio.domain.project.contract import TEXTS, maybe


class SubjectTraits(pa.DataFrameModel):
    """refs/subject.yaml: what the subject must have, must never show, and should avoid in motion."""

    must: maybe(TEXTS) = pa.Field(nullable=True)
    never: maybe(TEXTS) = pa.Field(nullable=True)
    avoid_in_motion: maybe(TEXTS) = pa.Field(nullable=True)
    identity_threshold: float | None = pa.Field(nullable=True, ge=0, le=1)
    style_shots: maybe(pl.List(pl.Int64)) = pa.Field(nullable=True)  # the owner's look shots: all stills match them
    subject_shots: maybe(pl.List(pl.Int64)) = pa.Field(nullable=True)  # the owner's subject: every still shows it
    same_threshold: float | None = pa.Field(nullable=True, ge=0, le=1)  # likeness to the subject shots
    real: bool | None = pa.Field(nullable=True)  # a real, documented individual: gather its pictures
    name: str | None = pa.Field(nullable=True)  # what an archive titles its pictures


class IdentityLine(pa.DataFrameModel):
    """The JSON line still_identity_worker.py prints: {"identity": {"<still path>": similarity or null}}."""

    identity: pl.List(pl.Struct({"key": pl.String, "value": pl.Float64}))
