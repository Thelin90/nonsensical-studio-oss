import json
from pathlib import Path

import pytest
import yaml

from nonsensical_studio.adapters.script.script_tools import script_state, script_tools
from nonsensical_studio.application.agent.run_agent import run_script
from nonsensical_studio.domain.machine.states import Failed
from tests.fakes import GOOD_LINES, FakeWriter, fake_dossier

GOOD = [(line, ["e1"]) for line in GOOD_LINES]
UNSOURCED = GOOD[:2] + [(GOOD_LINES[2], [])] + GOOD[3:]


def _run(root: Path, scripts: list[list[tuple[str, list[str]]]]) -> tuple[str, list[dict]]:
    events: list[dict] = []
    writer = FakeWriter(scripts)
    tools = script_tools(root, writer, fake_dossier, 2.92)
    return run_script(script_state(root, "a-topic"), writer.step, tools, events.append), events


def test_happy_path_writes_script_subject_and_upload_pack(tmp_path: Path) -> None:
    result, events = _run(tmp_path, [GOOD])
    assert result.startswith("script, subject and upload pack written")
    tools = [e["tool"] for e in events]
    assert tools == ["build_dossier", "write_script", "lint_script", "write_subject", "package", "finish"]
    assert (tmp_path / "narration.txt").read_text().splitlines() == GOOD_LINES
    assert len((tmp_path / "prompts.txt").read_text().splitlines()) == len(GOOD_LINES)
    assert json.loads((tmp_path / "era.json").read_text())["lines"]["1"] == ["e1"]
    assert yaml.safe_load((tmp_path / "refs" / "subject.yaml").read_text())["must"] == ["short hair"]
    assert "## Title\nThe Dog Nobody Could Stop" in (tmp_path / "upload.md").read_text()


def test_an_unsourced_line_is_rejected_then_the_rewrite_passes(tmp_path: Path) -> None:
    writer = FakeWriter([UNSOURCED, GOOD])
    events: list[dict] = []
    run_script(script_state(tmp_path, "a-topic"), writer.step, script_tools(tmp_path, writer, fake_dossier, 2.92),
               events.append)  # fmt: skip
    assert "The lint found: line 3 is tied to no event" in writer.instructions[1]
    assert f"2. {GOOD_LINES[1]}" in writer.instructions[1]  # the rewrite keeps the lines that passed
    assert "3. (write a new line: line 3 is tied to no event" in writer.instructions[1]  # and never sees the bad one
    lints = [e["result"] for e in events if e["tool"] == "lint_script"]
    assert lints == ["line 3 is tied to no event (every line needs a sourced fact)", "passes"]
    assert [e["tool"] for e in events].count("write_script") == 2


def test_an_unhedged_legend_fails_the_lint(tmp_path: Path) -> None:
    legend = GOOD[:1] + [("Rex was made captain of the ferry.", ["e2"])] + GOOD[2:]
    _, events = _run(tmp_path, [legend, GOOD])
    assert "line 2 states a legend as fact" in next(e["result"] for e in events if e["tool"] == "lint_script")


def test_spent_rewrites_fail_the_topic_with_the_lint_errors(tmp_path: Path) -> None:
    with pytest.raises(Failed, match="lint: line 3 is tied to no event"):
        _run(tmp_path, [UNSOURCED] * 4)
    assert not (tmp_path / "upload.md").exists()


def test_a_killed_step_resumes_from_its_files(tmp_path: Path) -> None:
    _run(tmp_path, [GOOD])
    (tmp_path / "upload.md").unlink()
    s = script_state(tmp_path, "a-topic")
    assert (s.dossier, s.written, s.subject, s.packaged) == (True, True, True, False)


def test_a_failed_dossier_fails_the_topic_with_its_error(tmp_path: Path) -> None:
    def no_article(topic: str) -> dict:  # type: ignore[type-arg]
        raise ValueError(f"no Wikipedia article for {topic!r}")

    writer = FakeWriter([GOOD])
    tools = script_tools(tmp_path, writer, no_article, 2.92)
    with pytest.raises(Failed, match="no Wikipedia article for 'a-topic'"):
        run_script(script_state(tmp_path, "a-topic"), writer.step, tools, lambda e: None)


def test_a_real_subject_gathers_its_pictures_by_name(tmp_path: Path) -> None:
    calls: list[tuple[str, bool | None]] = []
    writer = FakeWriter([GOOD])
    subject = writer.subject
    writer.subject = lambda dossier: subject(dossier) | {"real": True, "name": "the subject"}  # type: ignore[method-assign]
    tools = script_tools(tmp_path, writer, fake_dossier, 2.92, lambda n, r: calls.append((n, r)) or "2 pictures")
    events: list[dict] = []
    run_script(script_state(tmp_path, "a-topic"), writer.step, tools, events.append)
    assert calls == [("the subject", True)]
    assert next(e["result"] for e in events if e["tool"] == "write_subject").endswith("; 2 pictures")
    assert yaml.safe_load((tmp_path / "refs" / "subject.yaml").read_text())["real"] is True
