"""The thumbnail, drawn with Pillow."""

from pathlib import Path

from PIL import Image

from nonsensical_studio.adapters.render.slab_text import draw_slab_title

W, H = 1080, 1920


class SlabThumbnail:
    """Vertical thumbnail: the hook picture (signature strip cropped) with a big yellow slab title."""

    def render(self, image: Path, lines: list[str], out: Path) -> None:
        img = Image.open(image).convert("RGB")
        w, h = img.size
        img = img.crop((int(w * 0.045), 0, int(w * 0.955), int(h * 0.91))).resize((W, H), Image.Resampling.LANCZOS)
        draw_slab_title(img, lines, center_y=0.70, glow=True)
        img.save(out)
