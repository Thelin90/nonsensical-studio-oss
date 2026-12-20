"""Draws the final video with ffmpeg: shots, crossfades, captions, hook title and sound."""

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from nonsensical_studio.adapters.render.slab_text import draw_slab_title
from nonsensical_studio.config import CAPTION_FONT
from nonsensical_studio.domain.render.transitions import FADE, segment_seconds
from nonsensical_studio.models.render.motion import Motion
from nonsensical_studio.models.render.shot import Shot
from nonsensical_studio.models.render.timeline import Timeline

W, H, FPS = 1080, 1920, 24
CAPTION_SIZE = 104
CAPTION_Y = 1330
HOOK_CENTER_Y = 0.70
# FLUX paints fake artist signatures in the corners: crop the bottom 9% and 4.5% off each side.
CROP = "crop=iw*0.91:ih*0.91:iw*0.045:0"
MUSIC_VOLUME = 0.18  # about -15 dB before ducking; the narration pushes it further down while speaking
FADE_OUT = 1.5
AUDIO_FORMAT = "aformat=sample_rates=48000:channel_layouts=stereo"
# YouTube plays Shorts at about -14 LUFS and only turns loud videos DOWN, so quiet narration stays quiet.
LOUDNESS = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"  # loudnorm upsamples to 192k; many players mute 96k AAC


def audio_graph(voice: int, music: int | None, duration: float) -> list[str]:
    """Narration padded with silence; if there is a music bed, duck it under the voice and mix."""
    if music is None:
        return [f"[{voice}:a]{AUDIO_FORMAT},{LOUDNESS},apad[a]"]
    fade_start = max(0.0, duration - FADE_OUT)
    return [
        f"[{voice}:a]{AUDIO_FORMAT},apad,asplit=2[narr][key]",
        f"[{music}:a]{AUDIO_FORMAT},volume={MUSIC_VOLUME},afade=t=in:d=0.5,"
        f"afade=t=out:st={fade_start:.2f}:d={FADE_OUT}[bed]",
        "[bed][key]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=500[duck]",
        f"[narr][duck]amix=inputs=2:duration=first:normalize=0,{LOUDNESS}[a]",
    ]


MAX_SLOWDOWN = 1.75  # clips are made for 1.5x; up to this covers the longest shots, past it the last frame holds


def clip_filter(clip_seconds: float, shot_seconds: float) -> str:
    """Fit an animated clip to its shot: crop like the stills, slow it a little, hold the last frame if still short."""
    slow = min(MAX_SLOWDOWN, max(1.0, shot_seconds / clip_seconds))
    return (
        f"{CROP},scale={W}:{H}:flags=lanczos,setpts={slow:.3f}*(PTS-STARTPTS),fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={shot_seconds:.3f},trim=duration={shot_seconds:.3f},"
        "setpts=PTS-STARTPTS,setsar=1"
    )


CAPTION_MARGIN = 60  # pixels kept clear on each side (stroke + phone UI)


def fit_font(text: str, draw: ImageDraw.ImageDraw) -> ImageFont.FreeTypeFont:
    """The caption size, shrunk just enough that long captions ("headless chickens everywhere") fit the width."""
    size = CAPTION_SIZE
    font = ImageFont.truetype(str(CAPTION_FONT), size)
    while size > 40 and draw.textlength(text, font=font) > W - 2 * CAPTION_MARGIN:
        size -= 4
        font = ImageFont.truetype(str(CAPTION_FONT), size)
    return font


def _duration(media: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", media],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return float(out.strip())


def caption_enable(start: float, end: float) -> str:
    """Shown from start up to, not including, end. ffmpeg's between() includes both ends, so a frame exactly on a
    boundary (6.0 s = frame 144 at 24 fps) drew two captions on top of each other (review 2026-12-09)."""
    return f"gte(t,{start:.2f})*lt(t,{end:.2f})"


def crossfade_graph(starts: list[float], fade: float = FADE) -> list[str]:
    """Chain [s0][s1]... with crossfades, each centred on the next shot's start (the narration cue)."""
    if len(starts) == 1:
        return ["[s0]null[v0]"]
    graph, last = [], "s0"
    for k in range(1, len(starts)):
        out = "v0" if k == len(starts) - 1 else f"x{k}"
        offset = starts[k] - starts[0] - fade / 2
        graph.append(f"[{last}][s{k}]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[{out}]")
        last = out
    return graph


def _zoompan(shot: Shot, frames: int) -> tuple[str, str, str]:
    z, centre_x, centre_y = shot.zoom, "iw/2-iw/zoom/2", "ih/2-ih/zoom/2"
    match shot.motion:
        case Motion.EASED_ZOOM_IN:
            return f"1+{z}*(1-pow(1-on/{frames},2))", centre_x, centre_y
        case Motion.ZOOM_IN:
            return f"1+{z}*on/{frames}", centre_x, centre_y
        case Motion.ZOOM_OUT:
            return f"{1 + z}-{z}*on/{frames}", centre_x, centre_y
        case Motion.PAN:
            return f"{1 + z}", f"(iw-iw/zoom)*on/{frames}", centre_y


class FfmpegRenderer:
    """1080x1920 H.264 short: stills with camera motion, burned-in captions, hook title, narration."""

    def render(self, timeline: Timeline, workdir: Path, out: Path) -> None:
        workdir.mkdir(parents=True, exist_ok=True)
        inputs: list[str] = []
        graph: list[str] = []

        lengths = segment_seconds([s.duration for s in timeline.shots])
        for k, (shot, seconds) in enumerate(zip(timeline.shots, lengths, strict=True)):
            frames = max(1, round(seconds * FPS))
            if shot.clip:
                inputs += ["-i", shot.clip]
                graph.append(f"[{k}:v]{clip_filter(_duration(shot.clip), seconds)}[s{k}]")
                continue
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}", "-i", shot.image]
            z, x, y = _zoompan(shot, frames)
            graph.append(
                f"[{k}:v]{CROP},scale={2 * W}:{2 * H}:flags=lanczos,"
                f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
                f"trim=end_frame={frames},setpts=PTS-STARTPTS,setsar=1[s{k}]"
            )
        n = len(timeline.shots)
        graph += crossfade_graph([s.start for s in timeline.shots])

        audio_idx = n
        inputs += ["-i", timeline.audio]
        last, next_input = "v0", n + 1

        for i, cap in enumerate(timeline.captions):
            img = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            font = fit_font(cap.text, draw)
            tw = draw.textlength(cap.text, font=font)
            draw.text(((W - tw) / 2, 80), cap.text, font=font, fill="white", stroke_width=9, stroke_fill="black")
            png = workdir / f"cap{i:02d}.png"
            img.save(png)
            inputs += ["-i", str(png)]
            enable = caption_enable(cap.start, cap.end)
            graph.append(f"[{last}][{next_input}:v]overlay=0:{CAPTION_Y}:enable='{enable}'[c{i}]")
            last, next_input = f"c{i}", next_input + 1

        if timeline.hook:
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_slab_title(img, timeline.hook.lines, HOOK_CENTER_Y)
            png = workdir / "hook.png"
            img.save(png)
            inputs += ["-i", str(png)]
            graph.append(f"[{last}][{next_input}:v]overlay=0:0:enable='lt(t,{timeline.hook.until:.2f})'[hook]")
            last, next_input = "hook", next_input + 1

        music_idx = None
        if timeline.music:
            inputs += ["-stream_loop", "-1", "-i", timeline.music]
            music_idx = next_input
        graph += audio_graph(audio_idx, music_idx, timeline.duration)
        cmd = [
            "ffmpeg", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(graph),
            "-map", f"[{last}]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-t", f"{timeline.duration:.3f}", "-movflags", "+faststart", str(out),
        ]  # fmt: skip
        subprocess.run(cmd, check=True)
