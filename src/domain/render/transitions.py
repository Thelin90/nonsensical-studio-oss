"""Crossfade overlap and clip lengths."""

import math

FADE = 0.4  # seconds of crossfade between shots, centred on each narration cue
MAX_SLOWDOWN = 1.5  # clips are made long enough to need at most this slow-down
MIN_FRAMES, MAX_FRAMES, CLIP_FPS = 49, 121, 24  # Wan 2.2 TI2V-5B: 4n+1 frames, up to 5 s at 24 fps


def segment_seconds(durations: list[float], fade: float = FADE) -> list[float]:
    """How long each shot is rendered: half a fade extra at each side that has a neighbour to blend into."""
    n = len(durations)
    return [d + fade / 2 * ((k > 0) + (k < n - 1)) for k, d in enumerate(durations)]


def frames_for(seconds: float) -> int:
    """Clip frames so the motion fills the whole shot (no frozen last frame), within what Wan can make."""
    need = math.ceil(seconds / MAX_SLOWDOWN * CLIP_FPS)
    frames = 4 * math.ceil((need - 1) / 4) + 1
    return max(MIN_FRAMES, min(MAX_FRAMES, frames))
