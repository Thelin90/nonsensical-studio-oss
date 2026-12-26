"""Hardware choice for model workers: the best device present, its precision and data-loader settings.

`STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS` override each choice (Docker, Helm)."""

from collections.abc import Mapping


def pick_device(env: Mapping[str, str], cuda: bool, mps: bool) -> str:
    """`STUDIO_DEVICE`, else an NVIDIA GPU, then an Apple GPU, then the CPU."""
    return env.get("STUDIO_DEVICE") or ("cuda" if cuda else "mps" if mps else "cpu")


def precision(device: str, bf16: bool) -> str:
    """The half precision a device runs fast and close to fp32; the CPU stays in fp32."""
    if device.startswith("cuda"):
        return "bfloat16" if bf16 else "float16"
    return "float16" if device == "mps" else "float32"


def loader_settings(env: Mapping[str, str], device: str, macos: bool, cpus: int, batch: int) -> dict[str, int | bool]:
    """DataLoader keywords. macOS spawns loader processes (each re-imports torch), so it decodes in line by default."""
    workers = 0 if macos else min(4, max(cpus // 2, 0))
    return {
        "batch_size": int(env.get("STUDIO_BATCH", batch)),
        "num_workers": int(env.get("STUDIO_LOADER_WORKERS", workers)),
        "pin_memory": device.startswith("cuda"),
    }


def threads(env: Mapping[str, str], cpus: int) -> int:
    """CPU threads for torch: half the cores, so the rest of the machine stays responsive."""
    return int(env.get("STUDIO_THREADS", max(cpus // 2, 1)))
