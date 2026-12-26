from pathlib import Path

from nonsensical_studio.application.stills.generate_shots import BASE_SEED, generate_shots
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word
from tests.fakes import Calls, FakeImages, FakeRepo


def test_existing_shots_are_not_regenerated(tmp_path: Path, words: list[Word], script: Script, calls: Calls) -> None:
    repo = FakeRepo(tmp_path, script, words)
    repo.shot_path(2).write_text("keep me")
    generate_shots(repo, FakeImages(calls), hook_tries=1)
    assert "image shot02.png" not in " ".join(calls)
    assert repo.shot_path(2).read_text() == "keep me"


def test_hook_shot_gets_alternatives(tmp_path: Path, words: list[Word], script: Script, calls: Calls) -> None:
    generate_shots(FakeRepo(tmp_path, script, words), FakeImages(calls), hook_tries=3)
    assert f"image try01-{2 * BASE_SEED}.png seed={2 * BASE_SEED}" in calls
    assert f"image try01-{3 * BASE_SEED}.png seed={3 * BASE_SEED}" in calls


def test_only_makes_alternatives_without_touching_the_shot(
    tmp_path: Path, words: list[Word], script: Script, calls: Calls
) -> None:
    generate_shots(FakeRepo(tmp_path, script, words), FakeImages(calls), only=[2], tries=2)
    assert calls == [f"image try02-{n * BASE_SEED}.png seed={n * BASE_SEED}" for n in (2, 3)]


def test_a_reworded_prompt_makes_new_tries_and_keeps_the_old(
    tmp_path: Path, words: list[Word], script: Script, calls: Calls
) -> None:
    generate_shots(FakeRepo(tmp_path, script, words), FakeImages(calls), only=[2], tries=1)
    reworded = Script(script.narration, ["town", "geese scatter, whole figures", "geese win"], script.hook_lines)
    calls.clear()
    generate_shots(FakeRepo(tmp_path, reworded, words), FakeImages(calls), only=[2], tries=1)
    assert calls == [f"image try02-{2 * BASE_SEED}.png seed={2 * BASE_SEED}"]
    assert len(list(tmp_path.rglob(f"try02-{2 * BASE_SEED}-*.png"))) == 1  # the old try, kept aside
