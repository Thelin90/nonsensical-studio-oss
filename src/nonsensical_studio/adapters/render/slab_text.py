"""Yellow slab-serif title text, shared by the hook overlay and the thumbnail."""

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from nonsensical_studio.config import TITLE_FONT

YELLOW = (255, 221, 26)


def draw_slab_title(img: Image.Image, lines: list[str], center_y: float, glow: bool = False) -> None:
    """Draw lines centred around `center_y` (fraction of height), each ~88% of the width."""
    w, h = img.size
    probe = ImageFont.truetype(str(TITLE_FONT), 10)
    measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    size = min(int(10 * w * 0.88 / measure.textlength(line, font=probe)) for line in lines)
    font = probe.font_variant(size=size)
    line_h = int(size * 1.08)
    y0 = int(h * center_y) - line_h * len(lines) // 2
    if glow:  # soft dark halo behind the text for legibility on busy pictures
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        for i, line in enumerate(lines):
            tw = md.textlength(line, font=font)
            md.text(((w - tw) / 2, y0 + i * line_h), line, font=font, fill=200, stroke_width=30, stroke_fill=200)
        img.paste(Image.new(img.mode, (w, h), (20, 12, 5)), (0, 0), mask.filter(ImageFilter.GaussianBlur(28)))
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        draw.text(
            ((w - tw) / 2, y0 + i * line_h),
            line,
            font=font,
            fill=YELLOW,
            stroke_width=max(8, size // 14),
            stroke_fill="black",
        )
