"""Torch on whatever hardware is present, for workers (runs in their venv): import after adding the package root."""

import gc
import os
import sys
from typing import Any

import torch

from nonsensical_studio.domain.project.hardware import loader_settings, pick_device, precision, threads

DEVICE = pick_device(os.environ, torch.cuda.is_available(), torch.backends.mps.is_available())
HALF = getattr(torch, precision(DEVICE, DEVICE.startswith("cuda") and torch.cuda.is_bf16_supported()))
torch.set_num_threads(threads(os.environ, os.cpu_count() or 1))


def loader(batch: int) -> dict[str, Any]:
    """DataLoader keywords for this machine."""
    return loader_settings(os.environ, DEVICE, sys.platform == "darwin", os.cpu_count() or 1, batch)


def free() -> None:
    """Return cached GPU memory between heavy stages."""
    gc.collect()
    if DEVICE.startswith("cuda"):
        torch.cuda.empty_cache()
    elif DEVICE == "mps":
        torch.mps.empty_cache()


def sync() -> None:
    """Wait for queued GPU work, so timings measure it."""
    if DEVICE.startswith("cuda"):
        torch.cuda.synchronize()
    elif DEVICE == "mps":
        torch.mps.synchronize()


def gpu_gb() -> float | None:
    """GPU memory in use, in GB."""
    if DEVICE.startswith("cuda"):
        return torch.cuda.memory_allocated() / 2**30
    return torch.mps.driver_allocated_memory() / 2**30 if DEVICE == "mps" else None
