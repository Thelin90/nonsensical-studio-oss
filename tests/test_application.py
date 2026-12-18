from pathlib import Path

from application.generate_shots import BASE_SEED, generate_shots
from application.make_short import make_short
from fakes import (
    Calls,
    FakeImages,
    FakeProbe,
    FakeRenderer,
    FakeRepo,
    FakeThumbs,
    FakeTranscriber,
    FakeVoice,
)
from models.script import Script
from test_domain import NARRATION, WORDS

SCRIPT = Script(NARRATION, ["army", "emus scatter", "emus win"], ["ARMY VS", "EMUS?"])


def test_make_short_runs_every_step_in_order(tmp_path: Path) -> None:
    calls = Calls()
    repo = FakeRepo(tmp_path, SCRIPT, [])
    make_short(
        repo,
        FakeVoice(calls),
        FakeTranscriber(calls, WORDS),
        FakeImages(calls),
        FakeProbe(),
        FakeRenderer(calls),
        FakeThumbs(calls),
    )
    assert calls[:2] == ["voice", "transcribe"]
    assert [c for c in calls if c.startswith("image shot")] == [
        f"image shot0{i}.png seed={BASE_SEED}" for i in (1, 2, 3)
    ]
    assert calls[-2:] == ["render 3 shots", "thumbnail ARMY VS / EMUS?"]
    assert repo.timeline is not None and repo.timeline.hook is not None


def test_existing_shots_are_not_regenerated(tmp_path: Path) -> None:
    calls = Calls()
    repo = FakeRepo(tmp_path, SCRIPT, WORDS)
    repo.shot_path(2).write_text("keep me")
    generate_shots(repo, FakeImages(calls), hook_tries=1)
    assert "image shot02.png" not in " ".join(calls)
    assert repo.shot_path(2).read_text() == "keep me"


def test_hook_shot_gets_alternatives(tmp_path: Path) -> None:
    calls = Calls()
    generate_shots(FakeRepo(tmp_path, SCRIPT, WORDS), FakeImages(calls), hook_tries=3)
    assert f"image try01-{2 * BASE_SEED}.png seed={2 * BASE_SEED}" in calls
    assert f"image try01-{3 * BASE_SEED}.png seed={3 * BASE_SEED}" in calls


def test_only_makes_alternatives_without_touching_the_shot(tmp_path: Path) -> None:
    calls = Calls()
    generate_shots(FakeRepo(tmp_path, SCRIPT, WORDS), FakeImages(calls), only=[2], tries=2)
    assert calls == [f"image try02-{n * BASE_SEED}.png seed={n * BASE_SEED}" for n in (2, 3)]


def test_timeline_picks_up_music_bed_when_present(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from application.generate_music import generate_music

    class Music:
        def generate(self, style: str, seconds: float, seed: int, out) -> None:  # type: ignore[no-untyped-def]
            self.seconds = seconds
            out.write_text(style)

    class Probe:
        def duration(self, path) -> float:  # type: ignore[no-untyped-def]
            return 20.0

    from fakes import FakeRepo
    from models.script import Script

    repo = FakeRepo(tmp_path, Script("", [], []), [])
    music = Music()
    generate_music(repo, music, Probe(), "march")
    assert music.seconds == 22.0
    assert repo.music_path().read_text() == "march"


def test_a_reworded_prompt_makes_new_tries_and_keeps_the_old(tmp_path: Path) -> None:
    from models.script import Script

    calls = Calls()
    generate_shots(FakeRepo(tmp_path, SCRIPT, WORDS), FakeImages(calls), only=[2], tries=1)
    reworded = Script(SCRIPT.narration, ["army", "emus scatter, whole figures", "emus win"], SCRIPT.hook_lines)
    calls.clear()
    generate_shots(FakeRepo(tmp_path, reworded, WORDS), FakeImages(calls), only=[2], tries=1)
    assert calls == [f"image try02-{2 * BASE_SEED}.png seed={2 * BASE_SEED}"]
    assert len(list(tmp_path.rglob(f"try02-{2 * BASE_SEED}-*.png"))) == 1  # the old try, kept aside


def test_era_prompt_fills_the_template(tmp_path: Path) -> None:
    from adapters.claude_era import ClaudeEra

    prompt = ClaudeEra(Path("prompts/era.md")).prompt("Sergeant Stubby", "Sergeant Stubby", ["In 1917, a dog."])
    assert "1. In 1917, a dog." in prompt and '"events"' in prompt and "{" in prompt


def test_still_judge_prompt_is_built_from_still_judge_lessons() -> None:
    import yaml

    from adapters.claude_still_judge import ClaudeStillJudge
    from domain.context import judge_rules

    rules = judge_rules(yaml.safe_load(Path("knowledge/lessons.yaml").read_text()), "still-judge")
    judge = ClaudeStillJudge(Path("prompts/still_judge.md").read_text(), rules)
    prompt = judge.prompt(Path("shots/06.png"), 'He said "hi"', "Never show:\n- red armbands")
    assert len(rules) >= 5 and "red insignia" in prompt and "- red armbands" in prompt and "shots/06.png" in prompt
    assert judge.version.startswith("S-")


def test_still_judge_compares_the_subject_with_the_approved_reference(tmp_path: Path) -> None:
    from adapters.claude_still_judge import ClaudeStillJudge

    template = Path("prompts/still_judge.md").read_text()
    ref = tmp_path / "subject.png"
    ref.write_bytes(b"dog-a")
    with_ref = ClaudeStillJudge(template, [], reference=ref)
    prompt = with_ref.prompt(Path("shots/07.png"), "A spy.", "-")
    assert str(ref) in prompt and "reference picture wins" in prompt
    assert ClaudeStillJudge(template, []).version != with_ref.version  # no reference -> a different judge
    ref.write_bytes(b"dog-b")
    assert ClaudeStillJudge(template, [], reference=ref).version != with_ref.version  # new reference -> re-judge


def test_every_model_call_is_traced_even_when_it_fails(tmp_path: Path) -> None:
    import json as _json

    import pytest

    from adapters.trace import traced

    log = tmp_path / "traces.jsonl"
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    assert traced("still_judge", "m", f"look at {img}", [], lambda: {"issues": []}, log) == {"issues": []}
    with pytest.raises(ValueError):
        traced("era", "m", "p", [], lambda: (_ for _ in ()).throw(ValueError("no JSON")), log)
    spans = [_json.loads(x) for x in log.read_text().splitlines()]
    assert [s["kind"] for s in spans] == ["still_judge", "era"] and spans[0]["images"][0]["sha"]
    assert spans[0]["ok"] and not spans[1]["ok"] and "no JSON" in spans[1]["error"]
