import sys
from pathlib import Path

import pytest

from nonsensical_studio.adapters.project import worker


@pytest.fixture
def script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(worker, "VIDEO_GEN_PY", Path(sys.executable))
    path = tmp_path / "fake_worker.py"
    path.write_text("import sys\nprint('loading')\nprint('{\"a\": 1}')\nprint('{\"arg\": \"%s\"}' % sys.argv[1])\n")
    return path


def test_run_worker_returns_the_last_json_line(script: Path) -> None:
    assert worker.run_worker(script, ["x"], "failed") == {"arg": "x"}


def test_run_worker_raises_with_the_failure_text(script: Path) -> None:
    script.write_text("import sys\nsys.exit('boom')\n")
    with pytest.raises(RuntimeError, match="still identity failed: boom"):
        worker.run_worker(script, [], "still identity failed")
