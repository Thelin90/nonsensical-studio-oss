"""Data contracts for animation files: takes/manifest.jsonl events, animate.json shots and worker JSON lines."""

import pandera.polars as pa
import polars as pl

from nonsensical_studio.domain.animation.takes import ASPECTS
from nonsensical_studio.domain.project.contract import NUMBERS, TEXTS, maybe

VERDICT = pl.Struct(
    {"passed": pl.Boolean, "categories": TEXTS, "checks": TEXTS, "reasons": pl.String, "version": pl.String}
)


class TakeEvent(pa.DataFrameModel):
    """One line of takes/manifest.jsonl (shapes in domain/animation/takes.py)."""

    event: str = pa.Field(isin=["take", "eval", "pick", "label"])
    shot: int = pa.Field(ge=1)
    clip: str = pa.Field(str_length={"min_value": 1})
    key: str | None = pa.Field(nullable=True)
    seed: int | None = pa.Field(nullable=True)
    prompt: str | None = pa.Field(nullable=True)
    frames: int | None = pa.Field(nullable=True, ge=1)
    profile: str | None = pa.Field(nullable=True)
    source: str | None = pa.Field(nullable=True)
    note: str | None = pa.Field(nullable=True)
    by: str | None = pa.Field(nullable=True)
    category: str | None = pa.Field(nullable=True)
    ts: str | None = pa.Field(nullable=True)
    problems: maybe(TEXTS) = pa.Field(nullable=True)
    keep: maybe(TEXTS) = pa.Field(nullable=True)
    preferred_over: maybe(TEXTS) = pa.Field(nullable=True)
    scores: maybe(NUMBERS) = pa.Field(nullable=True)
    judge: maybe(VERDICT) = pa.Field(nullable=True)
    people: maybe(pl.List(pl.Struct({"at": pl.Float64, "what": pl.String}))) = pa.Field(nullable=True)

    @pa.check("keep")
    def keeps_known_aspects(cls, data: pa.PolarsData) -> pl.LazyFrame:
        return data.lazyframe.select(pl.col(data.key).list.eval(pl.element().is_in(ASPECTS)).list.all())

    @pa.dataframe_check
    def label_has_category(cls, data: pa.PolarsData) -> pl.LazyFrame:
        """A label names what is wrong (or "good")."""
        return data.lazyframe.select((pl.col("event") != "label") | pl.col("category").is_not_null())


class AnimateShot(pa.DataFrameModel):
    """One shot of animate.json: {"<shot>": "prompt"} or {"<shot>": {"prompt": ..., "checks": [...], ...}}."""

    shot: int = pa.Field(ge=1)
    prompt: str = pa.Field(str_length={"min_value": 1})
    checks: maybe(TEXTS) = pa.Field(nullable=True)
    keep: maybe(TEXTS) = pa.Field(nullable=True)
    intentional_still: bool | None = pa.Field(nullable=True)
    gate: maybe(NUMBERS) = pa.Field(nullable=True)


class ClipScoreLine(pa.DataFrameModel):
    """The JSON line clip_score_worker.py prints (models/animation/clip_score.py)."""

    regrowth: float
    head: float
    motion: float = pa.Field(ge=0)
    drift: float
    aesthetic: float
    sharpness: float = pa.Field(ge=0)
    grow: float | None = pa.Field(nullable=True)
    shrink: float | None = pa.Field(nullable=True)
    peak_motion: float | None = pa.Field(nullable=True)
    restyle: float | None = pa.Field(nullable=True)
    jitter: float | None = pa.Field(nullable=True)
    subject_motion: float | None = pa.Field(nullable=True)
    identity: float | None = pa.Field(nullable=True)
    identity_drop: float | None = pa.Field(nullable=True)


class PeopleLine(pa.DataFrameModel):
    """The JSON line people_worker.py prints: boxes [score, x0, y0, x1, y1] in the still and in each sampled frame."""

    times: pl.List(pl.Float64)
    still: pl.List(pl.List(pl.Float64))
    frames: pl.List(pl.List(pl.List(pl.Float64)))
