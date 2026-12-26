from pathlib import Path

from PIL import Image

from nonsensical_studio.adapters.stills.palette import match_palette, palette


def test_matching_moves_a_still_to_the_look_palette(tmp_path: Path) -> None:
    look, loud, out = tmp_path / "look.png", tmp_path / "loud.png", tmp_path / "out.png"
    Image.new("RGB", (8, 8), (150, 120, 90)).save(look)
    Image.new("RGB", (8, 8), (250, 20, 20)).save(loud)
    match_palette(loud, [look], out)
    assert abs(palette(out)[0] - palette(look)[0]) < abs(palette(loud)[0] - palette(look)[0])
