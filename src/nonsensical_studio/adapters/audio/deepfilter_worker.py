"""Runs inside ~/code/deepfilter/.venv (torch + deepfilternet), never imported by the studio.

usage: python deepfilter_worker.py IN_WAV OUT_WAV

DeepFilterNet3 (MIT/Apache 2.0) removes the room echo and noise a cloned voice copies from its reference. The output
has the same length and sample rate, so word timings stay valid. Audio passes through ffmpeg as raw float samples.
"""

import subprocess
import sys

import numpy as np
import torch
from df.enhance import enhance, init_df


def main() -> None:
    src, out = sys.argv[1:3]
    rate = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate", "-of", "csv=p=0", src],
        capture_output=True, text=True, check=True,
    ).stdout.split()[0]  # fmt: skip
    model, state, _ = init_df()
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", src, "-f", "f32le", "-ac", "1", "-ar", str(state.sr()), "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    x = torch.from_numpy(np.frombuffer(raw, np.float32).copy()).unsqueeze(0)
    with torch.inference_mode():
        y = enhance(model, state, x)[0, : x.shape[1]].numpy().astype(np.float32)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(state.sr()), "-ac", "1", "-i", "-",
         "-ar", rate, "-c:a", "pcm_f32le", out],
        input=y.tobytes(), check=True,
    )  # fmt: skip


if __name__ == "__main__":
    main()
