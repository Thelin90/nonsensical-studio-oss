import pytest

from nonsensical_studio.domain.project.contract import ContractError, checked
from nonsensical_studio.models.lake.contracts import AgentScore, EmbeddingLine, JudgeScore, PreferencePair


def test_eval_logs() -> None:
    assert checked([{"model": "m", "score": 0.8, "cases": 5, "misses": ["c1"], "ts": "t"}], AgentScore, "a")
    assert checked([{"ts": "t", "kind": "judge", "version": "v1", "caught": 3}], JudgeScore, "j")
    assert checked(
        [{"project": "p", "shot": 2, "chosen": "a.mp4", "rejected": "b.mp4", "why": "w"}], PreferencePair, "p"
    )
    assert checked([{"embedding": [0.1, -0.2]}], EmbeddingLine, "clip_embed_worker.py")
    with pytest.raises(ContractError, match="agent_scores.jsonl row 1 field score"):
        checked([{"model": "m", "score": 2.0, "cases": 5, "misses": [], "ts": "t"}], AgentScore, "agent_scores.jsonl")
    with pytest.raises(ContractError, match="field chosen"):
        checked([{"project": "p", "shot": 2, "rejected": "b.mp4"}], PreferencePair, "pairs.jsonl")
