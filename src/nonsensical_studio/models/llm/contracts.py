"""Data contract for knowledge/lessons.yaml: what the thinker and the judges learn from reviews."""

import pandera.polars as pa
import polars as pl

from nonsensical_studio.domain.project.contract import TEXTS, maybe

ROLES = ("thinker", "judge", "still-judge", "script", "packaging")


class Lesson(pa.DataFrameModel):
    """One lesson (CLAUDE.md, "Lessons"): judge roles read severity_rule, the others read rule."""

    id: str = pa.Field(unique=True, str_matches=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    rule: str = pa.Field(str_length={"min_value": 1})
    roles: TEXTS
    tags: maybe(TEXTS) = pa.Field(nullable=True)
    severity_rule: str | None = pa.Field(nullable=True)
    status: str | None = pa.Field(nullable=True, isin=["active", "retired"])

    @pa.check("roles")
    def known_roles(cls, data: pa.PolarsData) -> pl.LazyFrame:
        return data.lazyframe.select(pl.col(data.key).list.eval(pl.element().is_in(ROLES)).list.all())

    @pa.dataframe_check
    def judges_read_severity_rule(cls, data: pa.PolarsData) -> pl.LazyFrame:
        judged = pl.col("roles").list.eval(pl.element().is_in(["judge", "still-judge"])).list.any()
        return data.lazyframe.select(~judged | pl.col("severity_rule").is_not_null())
