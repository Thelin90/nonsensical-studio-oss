"""Data contracts for the logs and datasets the eval runs append: scores per version and preference pairs."""

import pandera.polars as pa
import polars as pl


class AgentScore(pa.DataFrameModel):
    """One line of logs/agent_scores.jsonl: the thinker's share of right tools in knowledge/agent_cases.yaml."""

    model: str
    score: float = pa.Field(ge=0, le=1)
    cases: int = pa.Field(ge=0)
    misses: pl.List(pl.String)
    ts: str


class AgentStep(pa.DataFrameModel):
    """One line of logs/<topic>-agent.jsonl (a shot) or logs/<topic>-script.jsonl: a tool called and its result."""

    tool: str
    instruction: str
    why: str
    result: str
    ts: str
    shot: int | None = pa.Field(nullable=True)


class JudgeScore(pa.DataFrameModel):
    """One line of logs/judge_scores.jsonl (the counts vary by judge kind) or datasets/finetune_opportunities.jsonl."""

    ts: str
    kind: str
    version: str


class PreferencePair(pa.DataFrameModel):
    """One line of datasets/preference_pairs.jsonl: the take the owner chose over another, and why."""

    project: str
    shot: int = pa.Field(ge=1)
    chosen: str
    rejected: str
    why: str | None = pa.Field(nullable=True)


class EmbeddingLine(pa.DataFrameModel):
    """A JSON line clip_embed_worker.py prints."""

    embedding: pl.List(pl.Float64)
