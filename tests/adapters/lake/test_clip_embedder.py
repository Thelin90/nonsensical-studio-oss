import sys
from pathlib import Path

import pytest

from nonsensical_studio.adapters.lake import clip_embedder

FAKE = """import json, sys
items = [json.loads(line) for line in sys.stdin]  # reads everything before it answers, like the real worker
print("loading")
print("\\n".join(json.dumps({"embedding": [float(len(i.get("text", i.get("image", ""))))]}) for i in items))
"""


@pytest.fixture
def fake_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clip_embedder, "VIDEO_GEN_PY", Path(sys.executable))
    monkeypatch.setattr(clip_embedder, "WORKER", tmp_path / "fake_worker.py")
    clip_embedder.WORKER.write_text(FAKE)


def test_embed_batch_keeps_input_order_for_mixed_kinds(fake_worker: None) -> None:
    items = [{"image": "a.png"}, {"text": "a dog"}, {"image": "long.png"}, {"text": "x"}]
    assert clip_embedder.embed_batch(items) == [[5.0], [5.0], [8.0], [1.0]]


def test_embed_batch_reads_a_large_batch_without_blocking(fake_worker: None) -> None:
    assert len(clip_embedder.embed_batch([{"text": "t" * 200}] * 2000)) == 2000


def test_embed_batch_skips_the_worker_for_no_items(fake_worker: None) -> None:
    clip_embedder.WORKER.write_text("raise SystemExit('never run')")
    assert clip_embedder.embed_batch([]) == []
