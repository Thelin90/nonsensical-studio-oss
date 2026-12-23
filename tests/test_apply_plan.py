import json
from pathlib import Path

from nonsensical_studio.main import _apply_plan


def test_apply_plan_writes_prompt_and_checks_and_keeps_other_keys(tmp_path: Path) -> None:
    path = tmp_path / "animate.json"
    path.write_text(json.dumps({"3": {"prompt": "old", "intentional_still": True}, "5": "a plain prompt"}))
    _apply_plan(path, 3, {"prompt": "new", "checks": ["four legs?"], "gate": None, "still_edit": None, "risks": []})
    _apply_plan(path, 5, {"prompt": "moves", "checks": [], "gate": {"min_motion": 0.2}})
    shots = json.loads(path.read_text())
    assert shots["3"] == {"prompt": "new", "intentional_still": True, "checks": ["four legs?"]}
    assert shots["5"] == {"prompt": "moves"}  # the thinker's gate is not applied
