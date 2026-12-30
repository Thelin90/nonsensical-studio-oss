"""Draw docs/media/pipeline.gif: the agent harness, step by step, from one project's media.

usage: python docs/media/make_pipeline_gif.py PROJECT_DIR [OUT.gif]   (needs Pillow and ffmpeg)
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1000, 560
BG, BOX, EDGE, TEXT, SUB = "#17191e", "#252931", "#3a3f48", "#e9eaec", "#9aa0a6"
DONE, NOW, NOW_FILL, BAD = "#2ea36b", "#f0b429", "#3b3322", "#d9534f"
FONTS = Path("/System/Library/Fonts/Supplemental")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


TITLE, BOLD, BODY, SMALL = (
    font("Impact.ttf", 26),
    font("Arial Bold.ttf", 13),
    font("Arial Unicode.ttf", 13),
    font("Arial.ttf", 11),
)

# node: (x, y, w, title, subtitle)
NODES = {
    "research": (20, 70, 130, "Research", "outlier views"),
    "era": (165, 70, 130, "Era dossier", "sourced facts"),
    "script": (310, 70, 130, "Script + voice", "your cloned voice"),
    "stills": (455, 70, 130, "Stills", "FLUX, 4 tries"),
    "thinker": (40, 172, 150, "Thinker", "picks the next tool"),
    "policy": (40, 240, 150, "Policy", "allowed tools, budgets"),
    "check": (230, 172, 165, "check_still", "judge, traits, one look"),
    "edit": (410, 172, 165, "edit_still", "Qwen edit, look ladder"),
    "plan": (230, 240, 165, "plan_motion", "prompt + its checks"),
    "animate": (410, 240, 165, "animate", "Wan 2.2 + metric gate"),
    "serving": (40, 308, 150, "Serving", "starts once it fits"),
    "finish": (230, 308, 165, "finish / give_up", "done, or open for you"),
    "state": (410, 308, 165, "Trajectory store", "every step, resumable"),
    "render": (20, 410, 130, "Render", "captions, music"),
    "review": (165, 410, 130, "Human review", "labels, --keep"),
    "lessons": (310, 410, 130, "studio learn", "cases, lessons"),
    "evals": (455, 410, 130, "Evals", "eval-gate, eval-agent"),
}
ORDER = ["research", "era", "script", "stills", "thinker", "check", "edit", "plan", "animate", "serving", "finish",
         "state", "render", "review", "lessons", "evals"]  # fmt: skip
ARROWS = [("research", "era"), ("era", "script"), ("script", "stills"), ("thinker", "check"), ("check", "edit"),
          ("plan", "animate"), ("finish", "state"), ("render", "review"), ("review", "lessons"),
          ("lessons", "evals")]  # fmt: skip


def box(d: ImageDraw.ImageDraw, key: str, state: str) -> None:
    x, y, w, title, sub = NODES[key]
    edge, fill = {"now": (NOW, NOW_FILL), "done": (DONE, BOX)}.get(state, (EDGE, BOX))
    d.rounded_rectangle((x, y, x + w, y + 46), 7, fill=fill, outline=edge, width=3 if state == "now" else 2)
    d.text((x + 10, y + 8), title, font=BOLD, fill=TEXT)
    d.text((x + 10, y + 27), sub, font=SMALL, fill=SUB)


def mid(key: str, side: str) -> tuple[int, int]:
    x, y, w, *_ = NODES[key]
    return {"r": (x + w, y + 23), "l": (x, y + 23), "b": (x + w // 2, y + 46), "t": (x + w // 2, y)}[side]


def arrow(d: ImageDraw.ImageDraw, a: tuple[int, int], b: tuple[int, int], points: tuple = ()) -> None:
    path = [a, *points, b]
    d.line(path, fill="#5a606b", width=2)
    (px, py), (bx, by) = path[-2], b
    dx, dy = (bx > px) - (bx < px), (by > py) - (by < py)
    d.polygon([(bx, by), (bx - 7 * dx - 4 * dy, by - 7 * dy - 4 * dx), (bx - 7 * dx + 4 * dy, by - 7 * dy + 4 * dx)],
              fill="#5a606b")  # fmt: skip


def diagram(d: ImageDraw.ImageDraw, step: int) -> None:
    d.text((20, 14), "NONSENSICAL STUDIO", font=TITLE, fill=TEXT)
    d.text((265, 24), "history Shorts, made locally, run by an agent, checked by evals", font=BODY, fill=SUB)
    d.rounded_rectangle((20, 146, 605, 372), 10, outline="#4b5563", width=2)
    d.text((32, 153), "AGENT PER SHOT  ·  just auto", font=BOLD, fill=NOW if 4 <= step <= 11 else SUB)
    for a, b in ARROWS:
        arrow(d, mid(a, "r"), mid(b, "l"))
    arrow(d, mid("stills", "b"), (520, 146))
    arrow(d, mid("thinker", "b"), mid("policy", "t"))
    arrow(d, mid("thinker", "r"), mid("check", "l"))
    arrow(d, mid("check", "b"), mid("plan", "t"))
    arrow(d, mid("policy", "r"), mid("plan", "l"))
    arrow(d, mid("animate", "b"), mid("state", "t"))
    arrow(d, mid("policy", "b"), mid("serving", "t"))
    arrow(d, (85, 372), mid("render", "t"))
    arrow(d, mid("evals", "t"), (520, 372))
    for i, key in enumerate(ORDER):
        box(d, key, "now" if i == step else "done" if i < step else "")
    thinker = ORDER.index("thinker")
    box(d, "policy", "now" if step == thinker else "done" if step > thinker else "")
    d.text((20, 532), "Every still, take, verdict, label and agent step is kept, as evals now and training data later.",
           font=SMALL, fill=SUB)  # fmt: skip


def card(img: Image.Image, d: ImageDraw.ImageDraw, title: str, lines: list[tuple[str, str]],
         pic: Image.Image | None = None) -> None:  # fmt: skip
    d.rounded_rectangle((625, 70, 980, 520), 10, fill="#1f2228")
    d.text((640, 82), title, font=BOLD, fill=NOW)
    y = 106
    for text, colour in lines:
        d.text((640, y), text, font=BODY, fill=colour)
        y += 19
    if pic:
        pic.thumbnail((320, 515 - y - 8))
        img.paste(pic, (640 + (320 - pic.width) // 2, y + 6))


def frame_at(video: Path, second: float, out: Path) -> Image.Image:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(second), "-i", str(video), "-frames:v", "1",
                    str(out)], check=True)  # fmt: skip
    return Image.open(out).convert("RGB")


def waveform(path: Path) -> Image.Image:
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    samples = [abs(int.from_bytes(raw[i : i + 2], "little", signed=True)) for i in range(0, len(raw), 2 * 50)]
    img = Image.new("RGB", (320, 120), "#1f2228")
    d, peak = ImageDraw.Draw(img), max(samples) or 1
    for x in range(160):
        v = samples[x * len(samples) // 160] / peak
        d.line((x * 2, 60 - v * 55, x * 2, 60 + v * 55), fill=NOW)
    return img


def main(project: Path, out: Path) -> None:
    tmp = Path(tempfile.mkdtemp())
    still = Image.open(project / "shots" / "01.png").convert("RGB")
    clip = frame_at(project / "clips" / "05.mp4", 1.5, tmp / "clip.png")
    render = frame_at(project / "short-animated.mp4", 2.2, tmp / "render.png")
    line = (project / "narration.txt").read_text().splitlines()[0]
    g, w, r, y = DONE, TEXT, BAD, NOW
    cards = [
        ("1. Research", [("Topics ranked by outlier views", w), ("Odd law           ██████████", y),
                         ("Old feud          ████", SUB), ("Failed invention  ███", SUB)], None),
        ("2. Era dossier", [("Dated events, people, places, dress.", w),
                            ("Each entry cites a Wikipedia page.", w), ("Every script line ties to one event.", g)],
         None),
        ("3. Script + voice", [(line[:40], y), (line[40:80], y), ("Your cloned voice, with word timings.", w)],
         waveform(project / "voice" / "narration.wav")),
        ("4. Stills", [("FLUX paints 4 tries per shot,", w), ("and the still judge keeps the best.", w)], still.copy()),
        ("5. Thinker = agent", [("Reads the line, the still and the steps", w),
                                ("so far, and picks one allowed tool.", w),
                                ("check · edit · plan · animate · finish", y), ("Code sets the order and budgets.", g)],
         None),
        ("6. check_still", [("Still judge, line and era         ✓", g), ("Trait questions vs the reference", w),
                            ("  short tail?     yes   ✓", g), ("One look, like the look shots  ✓", g)], still.copy()),
        ("7. edit_still", [("A wrong trait gets a Qwen edit of", w), ("only the subject, blended back in.", w),
                           ("An off-look still climbs a ladder,", w), ("colours first, then a redraw.", y)], None),
        ("8. plan_motion", [("• camera, slow push-in", w), ("• subject, ears twitch", w),
                            ("• one concrete moving thing", w), ("• checks for the gate and judge", g)], None),
        ("9. animate + gate", [("Wan 2.2 takes, then the metric gate", w), ("motion ✓  shape ✓  identity ✓", g),
                               ("drift ✓  regrowth ✓", g)], clip),
        ("10. Serving", [("Wan, Qwen-Edit and FLUX start once", w), ("they fit in memory. The vision model", w),
                         ("stays warm until they need its room.", w), ("just perf shows time and swap per call.", g)],
         None),
        ("11. finish / give_up", [("Passing shot, finish", g), ("Budget spent, logs/<topic>-open.md", r),
                                  ("for you to look at.", w)], None),
        ("12. Trajectory store", [("Every step and its model calls go to", w), ("machine.db in one transaction.", w),
                                  ("A killed run carries on.", g), ("just trajectory <topic> replays it.", y)], None),
        ("13. Render", [("Timeline, crossfades, captions,", w), ("music at -14 LUFS.", w)], render),
        ("14. Human review", [('"0:23 a third leg" -c limb_loss', y), ("--keep motion keeps the good part.", y),
                              ("Every note becomes a label.", w)], None),
        ("15. studio learn", [("Steps become agent cases, faults", w), ("become proposed lessons, labels", w),
                              ("re-fit the thresholds.", w)], None),
        ("16. Evals", [("eval-gate, every label called right", g), ("eval-agent, right tool per case", g),
                       ("Scores per version, before each release.", w)], None),
    ]  # fmt: skip
    frames = []
    for step, (title, lines, pic) in enumerate(cards):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        diagram(d, step)
        card(img, d, title, lines, pic)
        frames.append(img)
    end = Image.new("RGB", (W, H), BG)
    diagram(ImageDraw.Draw(end), len(ORDER))
    card(end, ImageDraw.Draw(end), "The loop", [("Each review makes the next run better.", w)], render)
    frames.append(end)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=[2200] * len(cards) + [3500], loop=0,
                   optimize=True)  # fmt: skip


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else "docs/media/pipeline.gif"))
