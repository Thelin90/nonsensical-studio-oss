"""Still to video with Wan 2.2, run through wan_worker.py or wan14b_worker.py."""

import subprocess
from pathlib import Path

from nonsensical_studio.config import VIDEO_GEN_DIR, tool_env

# A take runs up to an hour; a worker swapped out under memory pressure once sat 14 hours without output.
TAKE_TIMEOUT_S = 3 * 3600

WORKER = Path(__file__).with_name("wan_worker.py")
WORKER_14B = Path(__file__).with_name("wan14b_worker.py")
STYLE = "watercolour and ink illustration that comes alive, gentle natural motion, slow camera push-in, same style"


class WanAnimator:
    """Wan 2.2 TI2V-5B (Apache 2.0) image-to-video, in its own venv (torch/diffusers on the Mac GPU).

    Frames per call (49-121 at 24 fps) so the motion fills the whole shot; the renderer slows it at most ~1.5x.
    Native 704x1280: the worker frees the 11 GB text encoder before denoising so it fits in 24 GB.
    """

    def __init__(
        self,
        steps: int = 40,
        width: int = 704,
        height: int = 1280,
        guidance: float = 5.0,
        cache: float = 0.0,
        model: str = "base",
        fps: int = 24,
        anchor: float = 0.0,
        anchor_mode: str = "frame",
    ) -> None:
        self.steps, self.width, self.height, self.guidance = steps, width, height, guidance
        self.model, self.fps = model, fps  # "base" or "fastwan" (see wan_worker.py)
        self.cache = cache  # FirstBlockCache threshold, 0 = off (see wan_worker.py)
        self.anchor, self.anchor_mode = (
            anchor,
            anchor_mode,
        )  # fastwan: start timestep from the noised still, 0 = pure noise (see wan_worker.py)

    def animate(self, image: Path, prompt: str, seed: int, out: Path, frames: int) -> None:
        out.parent.mkdir(parents=True, exist_ok=True)
        python = VIDEO_GEN_DIR / ".venv" / "bin" / "python"
        if self.model == "a14b":
            self._animate_14b(python, image, prompt, seed, out, frames)
            return
        cmd = [
            str(python), str(WORKER), str(image), f"{prompt}. {STYLE}", str(out), str(seed),
            str(frames), str(self.steps), str(self.width), str(self.height), str(self.guidance),
            str(self.cache), self.model, str(self.fps), *([str(self.anchor), self.anchor_mode] if self.anchor else []),
        ]  # fmt: skip
        result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True, timeout=TAKE_TIMEOUT_S)
        if result.returncode != 0 or not out.exists():
            raise RuntimeError(f"animation failed for {image.name}: {result.stderr[-800:]}")

    def _animate_14b(self, python: Path, image: Path, prompt: str, seed: int, out: Path, frames: int) -> None:
        """A14B + Lightning at its native 16 fps and 480x832, then upscaled to 704x1280 and motion-interpolated to
        24 fps with ffmpeg, so the clip has the same length and size as a base take."""
        raw = out.with_name(f"{out.stem}-raw16.mp4")  # kept next to the take: the model's own output
        cmd = [
            str(python), str(WORKER_14B), str(image), f"{prompt}. {STYLE}", str(raw), str(seed),
            str(frames_at(frames, self.fps)), str(self.steps), str(self.width), str(self.height), str(self.fps),
        ]  # fmt: skip
        result = subprocess.run(cmd, env=tool_env(), capture_output=True, text=True, timeout=TAKE_TIMEOUT_S)
        if result.returncode != 0 or not raw.exists():
            raise RuntimeError(f"animation failed for {image.name}: {result.stderr[-800:]}")
        post = "scale=704:1280:flags=lanczos,minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:vsbmc=1"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", str(raw), "-vf", post, "-c:v", "libx264", "-crf", "16",
             "-pix_fmt", "yuv420p", str(out)],
            check=True,
        )  # fmt: skip


def frames_at(frames_24: int, fps: int) -> int:
    """The same duration at another frame rate, as Wan's 4n+1 frame count (121 at 24 fps -> 81 at 16 fps)."""
    n = round((frames_24 - 1) * fps / 24 / 4)
    return 4 * max(n, 1) + 1
