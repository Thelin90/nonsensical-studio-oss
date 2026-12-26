"""Phase timings, memory samples, a lazy loader and the shared sampling steps for the Wan workers (imported as a
sibling file); torch is imported only inside the functions that run in a worker."""

import json
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
GB = 1024**3


def swap_used_gb(text: str) -> float | None:
    """`sysctl -n vm.swapusage` -> used GB ("total = 2048.00M  used = 1024.00M  free = ...")."""
    m = re.search(r"used = ([\d.]+)([MG])", text)
    return None if not m else float(m.group(1)) / (1024 if m.group(2) == "M" else 1)


def swapouts_gb(text: str) -> float | None:
    """`vm_stat` -> GB swapped out since boot (Swapouts pages x page size)."""
    page = re.search(r"page size of (\d+) bytes", text)
    outs = re.search(r"Swapouts:\s+(\d+)", text)
    return None if not (page and outs) else int(outs.group(1)) * int(page.group(1)) / GB


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _runtime() -> Any:
    from nonsensical_studio.adapters.project import torch_runtime

    return torch_runtime


def _gpu_gb() -> float | None:
    try:
        return _runtime().gpu_gb()
    except ImportError:
        return None


class Memory:
    """Samples swap and GPU memory every `every` seconds on a daemon thread: start, peak and end."""

    def __init__(self, every: float = 2.0, sample: Callable[[], dict[str, float | None]] | None = None) -> None:
        self._every, self._sample = every, sample or self.read
        self._stop = threading.Event()
        self.start = self._sample()
        self.peak: dict[str, float | None] = {}
        self.end: dict[str, float | None] = {}
        self._thread = threading.Thread(target=self._loop, daemon=True)

    @staticmethod
    def read() -> dict[str, float | None]:
        return {
            "swap_gb": swap_used_gb(_run(["sysctl", "-n", "vm.swapusage"])),
            "swapouts_gb": swapouts_gb(_run(["vm_stat"])),
            "gpu_gb": _gpu_gb(),
        }

    def _take(self) -> None:
        now = self._sample()
        for k, v in now.items():
            if v is not None and (self.peak.get(k) is None or v > (self.peak[k] or 0.0)):
                self.peak[k] = v
        self.end = now

    def _loop(self) -> None:
        while not self._stop.wait(self._every):
            self._take()

    def begin(self) -> "Memory":
        self._take()
        self._thread.start()
        return self

    def finish(self) -> dict[str, float | None]:
        self._stop.set()
        self._take()
        before, after = self.start.get("swapouts_gb"), self.end.get("swapouts_gb")
        return {
            "swap_start_gb": _r(self.start.get("swap_gb")),
            "swap_peak_gb": _r(self.peak.get("swap_gb")),
            "swap_end_gb": _r(self.end.get("swap_gb")),
            "swapped_out_gb": _r(after - before) if before is not None and after is not None else None,
            "gpu_peak_gb": _r(self.peak.get("gpu_gb")),
        }


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 2)


class Profiler:
    """Seconds per named phase and per denoising step. Time spent in a phase during a step (e.g. loading the second
    expert) is left out of that step, so step times compare across options."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self.phases: dict[str, float] = {}
        self.steps: list[float] = []
        self._mark: float | None = None
        self._nested = 0.0

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        start = self._clock()
        try:
            yield
        finally:
            took = self._clock() - start
            self.phases[name] = round(self.phases.get(name, 0.0) + took, 2)
            self._nested += took

    def start_steps(self) -> None:
        self._mark, self._nested = self._clock(), 0.0

    def step(self) -> None:
        """Call at the end of each denoising step."""
        now = self._clock()
        if self._mark is not None:
            self.steps.append(round(now - self._mark - self._nested, 2))
        self._mark, self._nested = now, 0.0

    def on_step(self, _pipe: object, i: int, t: object, kwargs: dict[str, Any]) -> dict[str, Any]:
        """diffusers' callback_on_step_end: waits for the GPU, then ends the step."""
        _runtime().sync()
        self.step()
        return kwargs

    def end_steps(self, name: str = "decode") -> None:
        """After the pipeline returns: the time since the last step is the VAE decode and post-processing."""
        if self._mark is not None:
            self.phases[name] = round(self._clock() - self._mark - self._nested, 2)
        self._mark = None

    def result(self, memory: dict[str, float | None] | None = None, error: str = "") -> dict[str, Any]:
        out: dict[str, Any] = {"phases": self.phases, "steps": self.steps, "memory": memory or {}}
        if error:
            out["error"] = error[-300:]
        return out


def report(run: Callable[[Profiler], None]) -> None:
    """Runs the worker and prints its one {"profile": ...} line, also when it fails (where it ran out of memory)."""
    prof, memory = Profiler(), Memory().begin()
    error = ""
    try:
        run(prof)
    except BaseException as e:
        error = repr(e)
        raise
    finally:
        print(json.dumps({"profile": prof.result(memory.finish(), error)}), flush=True)


class Lazy:
    """Stands in for a model and loads it on first use: a call or a public attribute. Private probes such as
    `hasattr(x, "_hook")` answer AttributeError instead of loading."""

    def __init__(self, load: Callable[[], Any]) -> None:
        self._load, self._model = load, None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _get(self) -> Any:
        if self._model is None:
            self._model = self._load()
        return self._model

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._get(), name)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._get()(*args, **kwargs)


def encode(prof: Profiler, pipe: Any, prompt: str, negative: str, cfg: bool) -> Any:
    """Prompt embeddings on the device; the text encoder is freed before the transformers load."""
    import torch

    rt = _runtime()
    with prof.phase("text_encode"):
        pipe.text_encoder.to(rt.DEVICE)
        with torch.inference_mode():
            embeds = pipe.encode_prompt(prompt, negative, do_classifier_free_guidance=cfg, device=rt.DEVICE)
        pipe.text_encoder = None
        rt.free()
    return embeds


def generate(prof: Profiler, pipe: Any, image: str, out: str, seed: int, fps: int, lazy: Any = None,
             **call: Any) -> None:  # fmt: skip
    """Denoises on the device from a fixed seed, frees the transformers, then decodes in tiles and writes the mp4.
    `lazy` (a Lazy low-noise expert) is set after the move, which would otherwise load it."""
    import torch
    from diffusers.utils import export_to_video, load_image

    rt = _runtime()
    with prof.phase("to_device"):
        pipe.to(rt.DEVICE)
        pipe.vae.enable_tiling()
    pipe.transformer_2 = lazy or pipe.transformer_2
    still = load_image(image).resize((call["width"], call["height"]))
    prof.start_steps()
    with torch.inference_mode():
        latents = pipe(image=still, generator=torch.Generator("cpu").manual_seed(seed), output_type="latent",
                       callback_on_step_end=prof.on_step, **call).frames  # fmt: skip
        pipe.transformer = pipe.transformer_2 = None
        rt.free()
        latents = latents.to(pipe.vae.device, pipe.vae.dtype)
        mean = torch.tensor(pipe.vae.config.latents_mean).view(1, -1, 1, 1, 1).to(latents)
        inv_std = 1.0 / torch.tensor(pipe.vae.config.latents_std).view(1, -1, 1, 1, 1).to(latents)
        video = pipe.vae.decode(latents / inv_std + mean, return_dict=False)[0]
        video = pipe.video_processor.postprocess_video(video, output_type="np")[0]
    prof.end_steps("decode")
    with prof.phase("export"):
        export_to_video(video, out, fps=fps)
