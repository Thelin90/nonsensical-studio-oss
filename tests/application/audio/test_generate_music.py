from nonsensical_studio.application.audio.generate_music import generate_music
from nonsensical_studio.models.script.script import Script
from tests.fakes import FakeRepo


def test_timeline_picks_up_music_bed_when_present(tmp_path) -> None:  # type: ignore[no-untyped-def]

    class Music:
        def generate(self, style: str, seconds: float, seed: int, out) -> None:  # type: ignore[no-untyped-def]
            self.seconds = seconds
            out.write_text(style)

    class Probe:
        def duration(self, path) -> float:  # type: ignore[no-untyped-def]
            return 20.0

    repo = FakeRepo(tmp_path, Script("", [], []), [])
    music = Music()
    generate_music(repo, music, Probe(), "march")
    assert music.seconds == 22.0
    assert repo.music_path().read_text() == "march"
