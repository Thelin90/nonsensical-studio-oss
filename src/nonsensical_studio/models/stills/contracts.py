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
    poses: maybe(TEXTS) = pa.Field(nullable=True)  # pose words for the pose bank when refs/real/ is empty


class PoseLine(pa.DataFrameModel):
    """One try in refs/poses.jsonl: the subject painted into a real picture's pose, or into pose words."""

    source: str
    pose: str | None = pa.Field(nullable=True)  # refs/pose-<source>.png
    seed: int | None = pa.Field(nullable=True)
    likeness: float | None = pa.Field(nullable=True)  # best DINOv2 likeness to the subject shots
    bar: float | None = pa.Field(nullable=True)  # the best likeness a labelled other individual reached
    near: float | None = pa.Field(nullable=True)  # the best labelled other individual against this pose
    accepted: bool
    why: str


class IdentityLine(pa.DataFrameModel):
    """The JSON line still_identity_worker.py prints: {"identity": {"<still path>": similarity or null}}."""

    identity: pl.List(pl.Struct({"key": pl.String, "value": pl.Float64}))
