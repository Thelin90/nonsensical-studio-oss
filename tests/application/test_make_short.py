from pathlib import Path

from nonsensical_studio.application.make_short import make_short
from nonsensical_studio.application.stills.generate_shots import BASE_SEED
from nonsensical_studio.models.script.script import Script
from nonsensical_studio.models.script.word import Word
from tests.fakes import Calls, FakeImages, FakeProbe, FakeRenderer, FakeRepo, FakeThumbs, FakeTranscriber, FakeVoice


def test_make_short_runs_every_step_in_order(tmp_path: Path, words: list[Word], script: Script, calls: Calls) -> None:
    repo = FakeRepo(tmp_path, script, [])
    make_short(
        repo,
        FakeVoice(calls),
        FakeTranscriber(calls, words),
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
