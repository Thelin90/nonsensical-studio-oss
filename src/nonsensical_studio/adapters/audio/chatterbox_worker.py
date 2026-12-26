"""Runs inside ~/code/chatterbox/.venv (torch + chatterbox-tts), never imported by the studio.

usage: python chatterbox_worker.py TEXT_FILE REFERENCE_WAV OUT_WAV EXAGGERATION CFG_WEIGHT [SEED]
"""

import re
import sys
from pathlib import Path

import torch
import torchaudio
from chatterbox.tts import ChatterboxTTS

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE  # noqa: E402

MAX_CHARS = 220  # long passages drift; voice a few sentences at a time
PAUSE_SECONDS = 0.25


def chunks(text: str) -> list[str]:
    sentences = re.split(r"(?<=[.?!])\s+", text.strip())
    out: list[str] = []
    for s in sentences:
        if out and len(out[-1]) + len(s) < MAX_CHARS:
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def main() -> None:
    text_file, reference, out, exaggeration, cfg = sys.argv[1:6]
    torch.manual_seed(int(sys.argv[6]) if len(sys.argv) > 6 else 7)  # same take for the same seed
    model = ChatterboxTTS.from_pretrained(device=DEVICE)
    pause = torch.zeros(1, int(model.sr * PAUSE_SECONDS))
    parts = []
    for chunk in chunks(Path(text_file).read_text()):
        wav = model.generate(
            chunk, audio_prompt_path=reference, exaggeration=float(exaggeration), cfg_weight=float(cfg)
        )
        parts += [wav.cpu(), pause]
    torchaudio.save(out, torch.cat(parts, dim=1), model.sr)


if __name__ == "__main__":
    main()
